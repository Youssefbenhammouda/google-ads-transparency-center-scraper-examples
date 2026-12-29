"""A stand-in for the Apify client. It checks every call against the real client's signatures."""

import copy
import importlib
import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from apify_client import ApifyClient

import adsfetch

FIXTURES = Path(__file__).parent / "fixtures"
REAL = ApifyClient(token="not-a-token")


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def lookup(status, entry="nike.com", **changes):
    """A summary entry made from the recorded one."""
    record = copy.deepcopy(load("run-summary-complete.json")[0])
    return record | {"entry": entry, "status": status, "reason": f"Reason for {status}.", "adsReturned": 0} | changes


def ads_for(entry, count=4):
    return [ad | {"entry": entry} for ad in load("dataset-items.json")[:count]]


class FakeClient:
    def __init__(self, ads=(), summary=(), run_status="SUCCEEDED"):
        self.ads, self.summary, self.run_status = list(ads), summary, run_status
        self.started = []

    def _bind(self, real_method, *args, **kwargs):
        inspect.signature(real_method).bind(*args, **kwargs)

    def _run(self, status):
        return SimpleNamespace(
            id="run-1",
            status=status,
            status_message="message of the run",
            default_dataset_id="dataset-1",
            default_key_value_store_id="store-1",
        )

    def actor(self, actor_id):
        def start(**kwargs):
            self._bind(REAL.actor(actor_id).start, **kwargs)
            self.started.append({"actor": actor_id, **kwargs})
            return self._run("RUNNING")

        return SimpleNamespace(start=start)

    def run(self, run_id):
        assert run_id == "run-1"

        def wait_for_finish(**kwargs):
            self._bind(REAL.run(run_id).wait_for_finish, **kwargs)
            return self._run(self.run_status)

        return SimpleNamespace(wait_for_finish=wait_for_finish)

    def key_value_store(self, store_id):
        assert store_id == "store-1"

        def get_record(key):
            self._bind(REAL.key_value_store(store_id).get_record, key)
            assert key == "RUN_SUMMARY"
            return None if self.summary is None else {"key": key, "value": self.summary}

        return SimpleNamespace(get_record=get_record)

    def dataset(self, dataset_id):
        assert dataset_id == "dataset-1"

        def iterate_items(**kwargs):
            self._bind(REAL.dataset(dataset_id).iterate_items, **kwargs)
            return iter(self.ads)

        return SimpleNamespace(iterate_items=iterate_items)


@pytest.fixture(autouse=True)
def no_real_client(monkeypatch):
    """No test may build a client from the environment, whatever token the machine has."""

    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to use a real Apify client")

    monkeypatch.setattr(adsfetch, "ApifyClient", refuse)
    monkeypatch.delenv("APIFY_TOKEN", raising=False)


@pytest.fixture
def use_client(monkeypatch):
    """Make the examples use a stand-in client."""

    def use(**kwargs):
        client = FakeClient(**kwargs)
        monkeypatch.setattr(adsfetch, "_client_from_environment", lambda **options: client)
        return client

    return use


@pytest.fixture
def example():
    return importlib.import_module
