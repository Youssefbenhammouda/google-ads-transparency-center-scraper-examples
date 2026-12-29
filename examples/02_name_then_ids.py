"""Look a company name up with a maximum of one ad, then fetch the advertisers you choose by ID."""

import re

import _cli


def print_advertisers(advertisers):
    for advertiser in advertisers:
        _cli.show(f"  {advertiser['id']}  {advertiser.get('country') or '--'}  {advertiser['name']}")


def print_matches(result):
    for lookup in result.summary:
        if lookup["entryType"] != "name":
            _cli.show(f"{lookup['entry']} was read as a {lookup['entryType']}, not as a name.")
        if lookup["matchedAdvertisers"]:
            _cli.show("Matched advertisers:")
            print_advertisers(lookup["matchedAdvertisers"])
        if lookup["matchesMayBeIncomplete"]:
            _cli.show("There may be more matches. Use a more exact name to reach them.")
        if lookup["otherSuggestions"]:
            _cli.show("Similar names, not matched:")
            print_advertisers(lookup["otherSuggestions"])


def main(argv=None):
    parser = _cli.new_parser(__doc__)
    steps = parser.add_subparsers(dest="step", required=True)
    find = steps.add_parser("find", help="step 1: list the advertisers that match a name")
    find.add_argument("name", help='company name, for example "Nike"')
    _cli.add_common_options(find, max_ads=False)
    fetch = steps.add_parser("fetch", help="step 2: fetch the ads of the IDs you chose")
    fetch.add_argument("ids", nargs="+", help="advertiser IDs from step 1")
    _cli.add_common_options(fetch)
    args = parser.parse_args(argv)

    if args.step == "find":
        result = _cli.run(args, [args.name], max_ads_per_advertiser=1, max_advertisers_per_name=1)
    else:
        for value in args.ids:
            if not re.fullmatch(r"AR\d{20}", value):
                parser.error(f"{value} is not an advertiser ID (AR and 20 digits)")
        result = _cli.run(args, args.ids, max_ads_per_advertiser=args.max_ads)
    if result is None:
        return 0

    _cli.print_lookups(result)
    if args.step == "find":
        print_matches(result)
        _cli.show("Next: python examples/02_name_then_ids.py fetch ID [ID ...]")
    else:
        for ad in result.ads:
            _cli.print_ad(ad)
    return _cli.exit_code(result)


if __name__ == "__main__":
    _cli.start(main)
