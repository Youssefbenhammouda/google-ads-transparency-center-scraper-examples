"""The API token must never be shown, an error must never end in a traceback, and a run is started once.

These tests use the real Apify client, pointed at this machine.
"""

import functools
import http.server
import json
import os
import socket
import struct
import threading
import traceback
from datetime import timedelta
from types import SimpleNamespace

import impit
import pytest
from apify_client import ApifyClient
from conftest import FakeClient, ads_for, lookup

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
        monkeypatch.setattr(adsfetch, "ApifyClient", functools.partial(ApifyClient, api_url=url))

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
    threading.Thread(target=server.serve_forever, args=[0.02], daemon=True).start()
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
    monkeypatch.setattr(adsfetch, "_client_from_environment", lambda **options: client)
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
    monkeypatch.setattr(adsfetch, "_client_from_environment", lambda **options: client)
    message = run_example(example, capsys)
    assert "ended as FAILED without a summary: Failed with [APIFY_TOKEN]" in message
    assert "may still have been charged" in message


def test_unexpected_error_is_a_message(example, capsys, monkeypatch):
    def fail(**options):
        raise RuntimeError(f"broken near {MARKER}")

    monkeypatch.setattr(adsfetch, "_client_from_environment", fail)
    with pytest.raises(SystemExit) as stopped:
        _cli.start(lambda: example("01_competitor_ads_to_csv").main(["nike.com"]))
    assert stopped.value.code == "Unexpected error, RuntimeError: broken near [APIFY_TOKEN]"


def test_client_does_not_show_the_token(monkeypatch):
    monkeypatch.setattr(adsfetch, "ApifyClient", ApifyClient)
    client = adsfetch._client_from_environment()
    assert MARKER not in repr(client) + str(client) + repr(client.actor(adsfetch.ACTOR))


RUN = {
    "id": "run-1",
    "actId": "actor-1",
    "userId": "user-1",
    "startedAt": "2026-12-20T10:00:00.000Z",
    "status": "RUNNING",
    "meta": {"origin": "API"},
    "stats": {},
    "options": {"build": "latest", "timeoutSecs": 60, "memoryMbytes": 256, "diskMbytes": 512},
    "buildId": "build-1",
    "defaultKeyValueStoreId": "store-1",
    "defaultDatasetId": "dataset-1",
    "defaultRequestQueueId": "queue-1",
}
ADVICE = "a run may have started: check Apify Console"
RESET = None
LINGER_ZERO = struct.pack("hh" if os.name == "nt" else "ii", 1, 0)


def refusal(message):
    return {"error": {"type": "some-type", "message": message}}


@pytest.fixture
def scripted_api(api_at):
    """An API on this machine that gives the scripted answers, and the list of requests it got.

    An answer is (status, JSON value or raw bytes), or RESET to break the connection. The last
    answer to a kind of request is repeated.
    """
    servers = []

    def serve(start, wait=(), summary=(), ads=()):
        answers = {"start": list(start), "wait": list(wait), "summary": list(summary), "ads": list(ads)}
        received = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def answer(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                if self.command == "POST":
                    kind = "start"
                elif "/key-value-stores/" in self.path:
                    kind = "summary"
                else:
                    kind = "ads" if "/datasets/" in self.path else "wait"
                received.append(kind)
                script = answers[kind]
                answer = script.pop(0) if len(script) > 1 else script[0]
                if answer is RESET:
                    # Closing with a zero linger time sends a reset.
                    self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, LINGER_ZERO)
                    self.connection.close()
                    self.close_connection = True
                    return
                status, body = answer
                body = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                if kind == "ads":
                    for name in ("total", "count", "limit"):
                        self.send_header(f"X-Apify-Pagination-{name}", str(len(answer[1])))
                    self.send_header("X-Apify-Pagination-Offset", "0")
                    self.send_header("X-Apify-Pagination-Desc", "false")
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = answer

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.handle_error = lambda *args: None  # a reset connection is expected here
        threading.Thread(target=server.serve_forever, args=[0.02], daemon=True).start()
        servers.append(server)
        url = f"http://127.0.0.1:{server.server_port}"
        api_at(url)
        return url, received

    yield serve
    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (RESET, "Could not reach Apify's API"),
        ((500, refusal("Internal error")), "Internal error. The answer"),
        ((201, b"<html>"), "could not be read (InvalidResponseBodyError)"),
        ((201, []), "could not be read (ValueError)"),
    ],
    ids=["reset", "500", "not JSON", "not an object"],
)
def test_start_with_an_unknown_outcome_is_sent_once(example, capsys, scripted_api, answer, expected):
    _, received = scripted_api([answer])
    message = run_example(example, capsys)
    assert received == ["start"]
    assert expected in message
    assert ADVICE in message


def test_start_that_times_out_says_a_run_may_have_started(example, capsys, monkeypatch):
    def time_out(**kwargs):
        raise impit.ReadTimeout("no answer")

    client = SimpleNamespace(actor=lambda actor_id: SimpleNamespace(start=time_out))
    monkeypatch.setattr(adsfetch, "_client_from_environment", lambda **options: client)
    message = run_example(example, capsys)
    assert "(ReadTimeout)" in message
    assert ADVICE in message


@pytest.mark.parametrize("status", [400, 401, 402, 403, 404])
def test_refused_start_does_not_say_a_run_may_have_started(example, capsys, scripted_api, status):
    _, received = scripted_api([(status, refusal("Not enough usage to run paid Actor"))])
    message = run_example(example, capsys)
    assert received == ["start"]
    assert message.endswith(": Not enough usage to run paid Actor.")


def test_reads_are_still_retried(example, capsys, scripted_api):
    broken = (500, refusal("Internal error"))
    _, received = scripted_api(
        start=[(201, {"data": RUN})],
        wait=[broken, (200, {"data": RUN | {"status": "SUCCEEDED"}})],
        summary=[broken, (200, [])],
        ads=[broken, (200, [])],
    )
    assert example("01_competitor_ads_to_csv").main(["nike.com"]) == 0
    assert received == ["start", "wait", "wait", "summary", "summary", "ads", "ads"]


def test_a_client_that_was_passed_is_used_as_it_is(scripted_api):
    url, received = scripted_api([(500, refusal("Internal error")), (402, refusal("Not enough usage"))])
    client = ApifyClient(token=MARKER, api_url=url, max_retries=1, min_delay_between_retries=timedelta(0))
    with pytest.raises(adsfetch.AdsFetchError, match=f"Not enough usage. .*{ADVICE}"):
        adsfetch.fetch_ads(["nike.com"], client=client)
    assert received == ["start", "start"]  # so the first attempt may have started a run


@pytest.mark.parametrize("step", ["start", "wait"])
def test_answer_of_the_wrong_shape_is_not_quoted(example, capsys, scripted_api, step):
    wrong = {"data": RUN | {"status": "SUCCEEDED", "stats": f"Bearer {MARKER * 5}"}}
    scripted_api(start=[(201, wrong if step == "start" else {"data": RUN})], wait=[(200, wrong)])
    message = run_example(example, capsys)
    assert "could not be read (ResponseValidationError)" in message
    assert "input_value" not in message
    assert (ADVICE if step == "start" else "Run run-1 was started") in message


@pytest.mark.parametrize(
    ("name", "argv"),
    [
        ("01_competitor_ads_to_csv", ["x.com"]),
        ("02_name_then_ids", ["find", "X"]),
        ("03_date_window", ["x.com", "--from", "2026-12-01"]),
        ("04_new_ads_watch", ["x.com"]),
    ],
)
def test_printed_results_do_not_show_the_token(example, capsys, scripted_api, name, argv):
    run = RUN | {"id": f"run-{MARKER}"}
    entry = lookup("partial", "x.com", reason=f"Stopped at {MARKER}", adsReturned=1)
    entry["matchedAdvertisers"][0]["name"] = f"Name {MARKER}"
    ad = ads_for("x.com", 1)[0] | {"advertiserName": f"Name {MARKER}"}
    scripted_api(
        start=[(201, {"data": run})],
        wait=[(200, {"data": run | {"status": "FAILED"}})],
        summary=[(200, [entry])],
        ads=[(200, [ad]), (200, [])],  # the client reads pages until one is empty
    )
    assert example(name).main(argv) == 1
    printed = capsys.readouterr()
    assert "Stopped at [APIFY_TOKEN]" in printed.out
    assert "The run run-[APIFY_TOKEN] ended as FAILED" in printed.out
    assert "Started run run-[APIFY_TOKEN]" in printed.err
    assert "MARKER" not in printed.out + printed.err


def test_errors_after_the_start_do_not_show_the_token_in_the_run_id(example, capsys, scripted_api):
    run = RUN | {"id": f"run-{MARKER}"}
    scripted_api(start=[(201, {"data": run})], wait=[(403, refusal("No access"))])
    message = run_example(example, capsys)
    assert "No access. Run run-[APIFY_TOKEN] was started" in message
