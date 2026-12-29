"""Run the Google Ads Transparency Center Scraper on Apify and read its results."""

import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

from apify_client import ApifyClient

ACTOR = "youssefb/google-ads-transparency-center-scraper"
SUMMARY_KEY = "RUN_SUMMARY"
FORMATS = ("text", "image", "video")

DEFAULT_MAX_ADS = 20
DEFAULT_MAX_ADVERTISERS = 1
DEFAULT_MAX_CHARGE_USD = Decimal("0.50")

# The other statuses are partial, blocked and not_found.
FINISHED_STATUSES = ("complete", "empty")


class AdsFetchError(Exception):
    """The run could not be started, or it left no summary."""


@dataclass
class FetchResult:
    ads: list[dict]  # one row per ad
    summary: list[dict]  # one entry per lookup, with its status and reason
    run_id: str
    run_status: str


def is_finished(lookup):
    """True if the lookup ended normally, so its result can be relied on."""
    return lookup["status"] in FINISHED_STATUSES


def build_input(
    advertisers,
    *,
    region=None,
    date_from=None,
    date_to=None,
    formats=None,
    max_ads_per_advertiser=DEFAULT_MAX_ADS,
    max_advertisers_per_name=DEFAULT_MAX_ADVERTISERS,
    include_details=False,
    proxy_configuration=None,
):
    """Return the Actor's input. Raise ValueError for values it would not accept."""
    if isinstance(advertisers, str):
        raise ValueError("advertisers must be a list, not a single string")
    advertisers = [entry.strip() for entry in advertisers]
    if not advertisers or not all(advertisers):
        raise ValueError("give at least one advertiser, and no empty ones")
    if region and not re.fullmatch(r"[A-Za-z]{2}", region):
        raise ValueError("region must be a two-letter country code, for example FR")
    for value in (date_from, date_to):
        if value:
            _check_date(value)
    if date_to and not date_from:
        raise ValueError("an end date needs a start date")
    if date_to and date_to < date_from:
        raise ValueError("the end date is before the start date")
    if unknown := set(formats or ()) - set(FORMATS):
        raise ValueError(f"unknown formats: {', '.join(sorted(unknown))}")
    if max_ads_per_advertiser < 1:
        raise ValueError("the maximum of ads must be at least 1")
    if not 1 <= max_advertisers_per_name <= 10:
        raise ValueError("the maximum of advertisers per name must be from 1 to 10")

    run_input = {
        "advertisers": advertisers,
        "maxAdsPerAdvertiser": max_ads_per_advertiser,
        "maxAdvertisersPerName": max_advertisers_per_name,
    }
    optional = {
        "region": region,
        "dateFrom": date_from,
        "dateTo": date_to,
        "formats": list(dict.fromkeys(formats or ())),
        "includeDetails": include_details,
        "proxyConfiguration": proxy_configuration,
    }
    return run_input | {key: value for key, value in optional.items() if value}


def spending_limit(value):
    """Return the limit as a Decimal, which is what apify-client takes."""
    try:
        limit = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(f"{value} is not an amount in USD") from None
    if not limit.is_finite() or limit <= 0:
        raise ValueError("the spending limit must be above 0")
    return limit


def fetch_ads(advertisers, *, max_total_charge_usd=DEFAULT_MAX_CHARGE_USD, client=None, **options):
    """Start one paid run, wait for it and return its ads and its summary.

    `options` are the keyword arguments of `build_input`. `max_total_charge_usd`
    is the spending limit of the run. Read the summary before trusting the ads:
    a lookup without ads can be blocked, not only empty.
    """
    run_input = build_input(advertisers, **options)
    limit = spending_limit(max_total_charge_usd)
    client = client or _client_from_environment()

    run = client.actor(ACTOR).start(run_input=run_input, max_total_charge_usd=limit)
    # Shown at once: if the wait is interrupted, the run goes on and can be found by this ID.
    print(f"Started run {run.id}, spending limit ${limit}. Waiting for it to end.", file=sys.stderr)
    run = client.run(run.id).wait_for_finish() or run

    record = client.key_value_store(run.default_key_value_store_id).get_record(SUMMARY_KEY)
    if record is None:
        detail = f": {run.status_message}" if run.status_message else ""
        raise AdsFetchError(f"Run {run.id} ended as {run.status} without a summary{detail}")
    ads = list(client.dataset(run.default_dataset_id).iterate_items())
    return FetchResult(ads=ads, summary=record["value"], run_id=run.id, run_status=run.status)


def _check_date(value):
    try:
        valid = datetime.strptime(value, "%Y-%m-%d").strftime("%Y-%m-%d") == value
    except ValueError:
        valid = False
    if not valid:
        raise ValueError(f"{value} is not a date written as YYYY-MM-DD")


def _client_from_environment():
    token = os.environ.get("APIFY_TOKEN")
    if not token:
        raise AdsFetchError("Set the APIFY_TOKEN environment variable to your Apify API token.")
    return ApifyClient(token=token)
