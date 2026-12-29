from decimal import Decimal

import pytest
from conftest import FakeClient, load, lookup

import adsfetch


def test_starts_the_actor_and_returns_ads_and_summary():
    ads, summary = load("dataset-items.json"), load("run-summary-complete.json")
    client = FakeClient(ads, summary)
    result = adsfetch.fetch_ads(["nike.com"], client=client, max_ads_per_advertiser=10)
    assert result.ads == ads
    assert result.summary == summary
    assert (result.run_id, result.run_status) == ("run-1", "SUCCEEDED")
    assert client.started == [
        {
            "actor": "youssefb/google-ads-transparency-center-scraper",
            "run_input": {"advertisers": ["nike.com"], "maxAdsPerAdvertiser": 10, "maxAdvertisersPerName": 1},
            "max_total_charge_usd": Decimal("0.50"),
        }
    ]


@pytest.mark.parametrize("value", [0.1, "0.1", Decimal("0.1")])
def test_spending_limit_is_passed_as_an_exact_decimal(value):
    client = FakeClient(summary=[])
    adsfetch.fetch_ads(["nike.com"], client=client, max_total_charge_usd=value)
    assert client.started[0]["max_total_charge_usd"] == Decimal("0.1")


@pytest.mark.parametrize("value", [None, 0, -1, "nan", "inf", "abc"])
def test_no_run_without_a_usable_spending_limit(value):
    client = FakeClient()
    with pytest.raises(ValueError):
        adsfetch.fetch_ads(["nike.com"], client=client, max_total_charge_usd=value)
    assert client.started == []


@pytest.mark.parametrize(
    ("status", "finished"),
    [("complete", True), ("empty", True), ("partial", False), ("blocked", False), ("not_found", False)],
)
def test_only_complete_and_empty_count_as_finished(status, finished):
    result = adsfetch.fetch_ads(["nike.com"], client=FakeClient(summary=[lookup(status)]))
    assert adsfetch.is_finished(result.summary[0]) is finished


def test_a_failed_run_still_returns_what_it_left():
    client = FakeClient(load("dataset-items.json"), load("run-summary-partial.json"), run_status="TIMED-OUT")
    result = adsfetch.fetch_ads(["nike.com"], client=client)
    assert result.run_status == "TIMED-OUT"
    assert len(result.ads) == 4


def test_a_run_without_a_summary_is_an_error():
    with pytest.raises(adsfetch.AdsFetchError, match="run-1 ended as FAILED.*message of the run"):
        adsfetch.fetch_ads(["nike.com"], client=FakeClient(summary=None, run_status="FAILED"))


def test_missing_token_is_an_error():
    with pytest.raises(adsfetch.AdsFetchError, match="APIFY_TOKEN"):
        adsfetch.fetch_ads(["nike.com"])


@pytest.mark.parametrize(
    ("advertisers", "options"),
    [
        ("nike.com", {}),
        ([], {}),
        (["nike.com", " "], {}),
        (["nike.com"], {"region": "FRA"}),
        (["nike.com"], {"date_from": "2026-2-1"}),
        (["nike.com"], {"date_from": "2026-02-30"}),
        (["nike.com"], {"date_to": "2026-12-10"}),
        (["nike.com"], {"date_from": "2026-12-10", "date_to": "2026-12-01"}),
        (["nike.com"], {"formats": ["audio"]}),
        (["nike.com"], {"max_ads_per_advertiser": 0}),
        (["nike.com"], {"max_advertisers_per_name": 11}),
    ],
)
def test_input_the_actor_would_refuse_is_an_error(advertisers, options):
    with pytest.raises(ValueError):
        adsfetch.build_input(advertisers, **options)
