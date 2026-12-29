"""The API token must never be shown, and an error must never end in a traceback.

These tests use the real Apify client, pointed at this machine.
"""

import functools
import http.server
import json
import socket
import threading
import traceback

import pytest
from apify_client import ApifyClient
from conftest import FakeClient

import _cli
import adsfetch

MARKER = "MARKER-not-a-real-token"


@pytest.fixture(autouse=True)
def token(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("APIFY_TOKEN", MARKER)


@pytest.fixture
def api_at(monkeypatch):
    """Point the real client at an address on this machine."""

    def point(url):
        monkeypatch.setattr(adsfetch, "ApifyClient", functools.partial(ApifyClient, api_url=url, max_retries=0))

    return point


@pytest.fixture
def closed_port():
    with socket.socket() as reserved:  # bound but not listening, so connections are refused
        reserved.bind(("127.0.0.1", 0))
        yield f"http://127.0.0.1:{reserved.getsockname()[1]}"


@pytest.fixture
def echoing_api():
    """An API that answers 401 and quotes the Authorization header it got."""
    received = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            received.append(self.headers["Authorization"])
            body = json.dumps({"error": {"type": "bad-token", "message": f"Refused: {received[-1]}"}}).encode()
            self.send_response(401)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", received
    server.shutdown()
    server.server_close()


def run_example(example, capsys, name="01_competitor_ads_to_csv"):
    """Run an example as the command line does. Return its message after checking that all output is safe."""
    main = example(name).main
    with pytest.raises(SystemExit) as stopped:
        _cli.start(lambda: main(["nike.com"]))
    message = stopped.value.code  # Python prints a text code on stderr and exits with 1
    assert isinstance(message, str)
    printed = capsys.readouterr()
    everything = printed.out + printed.err + message + "".join(traceback.format_exception(stopped.value))
    assert "MARKER" not in everything
    assert "Traceback" not in printed.out + printed.err + message
    return message


@pytest.mark.parametrize(
    "value",
    [f"{MARKER}\nMARKER", f"{MARKER}\r\nX", f"{MARKER} X", f"{MARKER}\tX", f"{MARKER}\x01", f"{MARKER}\x7f", f"{MARKER}é"],
)
def test_malformed_token_is_refused_without_showing_it(example, capsys, monkeypatch, value):
    monkeypatch.setenv("APIFY_TOKEN", value)
    assert "APIFY_TOKEN has a space, a line break" in run_example(example, capsys)
    with pytest.raises(adsfetch.AdsFetchError) as raised:
        adsfetch.fetch_ads(["nike.com"])
    assert "MARKER" not in "".join(traceback.format_exception(raised.value))


@pytest.mark.parametrize("value", ["", " ", "\r\n"])
def test_blank_token_counts_as_missing(example, capsys, monkeypatch, value):
    monkeypatch.setenv("APIFY_TOKEN", value)
    assert "Set the APIFY_TOKEN" in run_example(example, capsys)


@pytest.mark.parametrize("around", ["{}\n", "{}\r\n", " {}\t"])
def test_whitespace_around_the_token_is_removed(example, capsys, monkeypatch, api_at, echoing_api, around):
    url, received = echoing_api
    api_at(url)
    monkeypatch.setenv("APIFY_TOKEN", around.format(MARKER))
    run_example(example, capsys)
    assert received == [f"Bearer {MARKER}"]


def test_no_connection_is_one_line(example, capsys, api_at, closed_port):
    api_at(closed_port)
    message = run_example(example, capsys)
    assert message.startswith("Error: Could not reach Apify's API (ConnectError).")
    assert "\n" not in message


def test_api_error_is_one_line_without_the_token(example, capsys, api_at, echoing_api):
    api_at(echoing_api[0])
    message = run_example(example, capsys)
    assert "Refused: Bearer [APIFY_TOKEN]" in message
    assert "\n" not in message


def test_connection_lost_during_the_wait_names_the_run(example, capsys, monkeypatch, closed_port):
    client = FakeClient()
    client.run = ApifyClient(token=MARKER, api_url=closed_port, max_retries=0).run
    monkeypatch.setattr(adsfetch, "_client_from_environment", lambda: client)
    message = run_example(example, capsys)
    assert "Could not reach Apify's API" in message
    assert "Run run-1 was started and may still be going" in message


def test_failed_run_without_a_summary(example, capsys, monkeypatch):
    client = FakeClient(summary=None, run_status="FAILED")
    recorded_run = client._run

    def run_with_token_in_message(status):
        run = recorded_run(status)
        run.status_message = f"Failed with {MARKER}"
        return run

    client._run = run_with_token_in_message
    monkeypatch.setattr(adsfetch, "_client_from_environment", lambda: client)
    message = run_example(example, capsys)
    assert "ended as FAILED without a summary: Failed with [APIFY_TOKEN]" in message
    assert "may still have been charged" in message


def test_unexpected_error_is_a_message(example, capsys, monkeypatch):
    def fail():
        raise RuntimeError(f"broken near {MARKER}")

    monkeypatch.setattr(adsfetch, "_client_from_environment", fail)
    with pytest.raises(SystemExit) as stopped:
        _cli.start(lambda: example("01_competitor_ads_to_csv").main(["nike.com"]))
    assert stopped.value.code == "Unexpected error, RuntimeError: broken near [APIFY_TOKEN]"


def test_client_does_not_show_the_token(monkeypatch):
    monkeypatch.setattr(adsfetch, "ApifyClient", ApifyClient)
    client = adsfetch._client_from_environment()
    assert MARKER not in repr(client) + str(client) + repr(client.actor(adsfetch.ACTOR))
