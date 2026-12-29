"""Save the ads of several competitors in one CSV file."""

import csv

import _cli

COLUMNS = [
    "entry",
    "advertiserId",
    "advertiserName",
    "creativeId",
    "format",
    "firstShown",
    "lastShown",
    "imageUrl",
    "previewUrl",
    "adUrl",
    "inputRegionFilter",
    "scrapedAt",
]


def write_csv(ads, path):
    # utf-8-sig: Excel then reads accented names correctly.
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(ads)


def main(argv=None):
    parser = _cli.new_parser(__doc__)
    parser.add_argument("advertisers", nargs="+", help="domains or pasted Transparency Center links")
    parser.add_argument("--output", default="ads.csv", help="CSV file, replaced if it exists (default: %(default)s)")
    _cli.add_common_options(parser)
    args = parser.parse_args(argv)

    if not args.dry_run:
        _cli.check_writable(args.output)
    result = _cli.run(args, args.advertisers, max_ads_per_advertiser=args.max_ads)
    if result is None:
        return 0

    write_csv(result.ads, args.output)
    _cli.print_lookups(result)
    _cli.show(f"Wrote {len(result.ads)} ads to {args.output}")
    return _cli.exit_code(result)


if __name__ == "__main__":
    _cli.start(main)
