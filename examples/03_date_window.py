"""Fetch ads shown in a date range and count them per format."""

from collections import Counter

import _cli


def main(argv=None):
    parser = _cli.new_parser(__doc__)
    parser.add_argument("advertisers", nargs="+", help="domains, names, advertiser IDs or pasted links")
    parser.add_argument("--from", dest="date_from", required=True, metavar="YYYY-MM-DD", help="first day")
    parser.add_argument("--to", dest="date_to", metavar="YYYY-MM-DD", help="last day (default: today)")
    _cli.add_common_options(parser)
    args = parser.parse_args(argv)

    result = _cli.run(
        args,
        args.advertisers,
        date_from=args.date_from,
        date_to=args.date_to,
        max_ads_per_advertiser=args.max_ads,
    )
    if result is None:
        return 0

    _cli.print_lookups(result)
    _cli.show(f"Fetched ads per format, at most {args.max_ads} ads for each advertiser or domain:")
    for name, count in Counter(ad["format"] for ad in result.ads).most_common():
        _cli.show(f"  {name}: {count}")
    code = _cli.exit_code(result)
    if code:
        _cli.show("The run or a lookup did not finish, so these counts are not whole.")
    return code


if __name__ == "__main__":
    _cli.start(main)
