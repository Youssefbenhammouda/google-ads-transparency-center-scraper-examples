"""What the examples share: common options, --dry-run, and printing."""

import argparse
import json
import sys
from pathlib import Path

# Lets the examples import adsfetch when run as `python examples/<name>.py`.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from apify_client.errors import ApifyClientError

import adsfetch


def new_parser(description):
    return argparse.ArgumentParser(description=description, epilog="Runs are paid. The token is read from APIFY_TOKEN.")


def add_common_options(parser, *, max_ads=True):
    if max_ads:
        parser.add_argument(
            "--max-ads",
            type=int,
            default=adsfetch.DEFAULT_MAX_ADS,
            help="most ads for each advertiser or domain (default: %(default)s)",
        )
    parser.add_argument("--region", help="only ads shown in this country, for example FR (default: anywhere)")
    parser.add_argument(
        "--max-charge",
        default=str(adsfetch.DEFAULT_MAX_CHARGE_USD),
        metavar="USD",
        help="spending limit for the run (default: %(default)s)",
    )
    parser.add_argument("--dry-run", action="store_true", help="print the input and start nothing")


def run(args, advertisers, **options):
    """Fetch the ads, or print the input and return None with --dry-run."""
    options = {"region": args.region, **options}
    if args.dry_run:
        run_input = adsfetch.build_input(advertisers, **options)
        limit = adsfetch.spending_limit(args.max_charge)
        print(json.dumps(run_input, indent=2, ensure_ascii=False))
        print(f"Dry run: nothing was started. The spending limit would be ${limit}.", file=sys.stderr)
        return None
    return adsfetch.fetch_ads(advertisers, max_total_charge_usd=args.max_charge, **options)


def print_lookups(result):
    """Print the status and reason of every lookup."""
    if result.run_status != "SUCCEEDED":
        print(f"The run ended as {result.run_status}.")
    for lookup in result.summary:
        print(f"{lookup['entry']}: {lookup['status']}, {lookup['adsReturned']} ads. {lookup['reason']}")
    counted = sum(lookup["adsReturned"] for lookup in result.summary)
    if len(result.ads) < counted:
        print(f"Warning: read {len(result.ads)} rows, but the summary counts {counted}. See run {result.run_id}.")


def print_ad(ad):
    print(f"  {ad['format']:<7} {ad['firstShown']} to {ad['lastShown']}  {ad['advertiserName']}  {ad['adUrl']}")


def exit_code(result):
    """0 if every lookup finished, 1 if any is partial, blocked or not_found."""
    return 0 if all(adsfetch.is_finished(lookup) for lookup in result.summary) else 1


def check_writable(path):
    """Fail before a paid run, not after it, if the file cannot be written."""
    path = Path(path)
    existed = path.exists()
    with path.open("a"):
        pass
    if not existed:
        path.unlink()


def start(main):
    """Run an example's main function and turn expected errors into one line."""
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")  # a name the console cannot show must not stop the example
    try:
        sys.exit(main())
    except (adsfetch.AdsFetchError, ApifyClientError, ValueError, OSError) as error:
        sys.exit(f"Error: {error}")
    except KeyboardInterrupt:
        sys.exit("Stopped waiting. A run that had started goes on: abort it in Apify Console if you do not want it.")
