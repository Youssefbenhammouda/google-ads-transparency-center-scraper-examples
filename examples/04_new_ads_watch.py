"""Report only the ads that earlier runs of this example have not seen."""

import json
import os
from pathlib import Path

import _cli
from adsfetch import is_finished


def load_seen(path):
    """Return {entry: [creativeId, ...]}, empty if there is no file yet."""
    path = Path(path)
    if not path.exists():
        return {}
    try:
        seen = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise ValueError(f"{path} cannot be read ({error.strerror}). No run was started.") from None
    except ValueError:
        seen = None
    if not isinstance(seen, dict) or not all(_is_id_list(ids) for ids in seen.values()):
        raise ValueError(
            f"{path} is damaged or was not written by this example. No run was started. "
            "Repair the file, or move it away to start with an empty one."
        )
    return seen


def _is_id_list(value):
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def save_seen(seen, path):
    # Written aside and then swapped in, so an interruption cannot leave half a file.
    temporary = Path(f"{path}.tmp")
    temporary.write_text(json.dumps(seen, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def compare(result, seen):
    """Return one report per lookup, and the updated copy of `seen`.

    Only lookups that finished change `seen`. The unseen ads of the others are
    reported again next time.
    """
    known = {creative_id for ids in seen.values() for creative_id in ids}
    updated = dict(seen)
    reports = []
    for lookup in result.summary:
        entry = lookup["entry"]
        ads = [ad for ad in result.ads if ad["entry"] == entry]
        # Fewer rows than the summary counts means some could not be read.
        finished = is_finished(lookup) and len(ads) >= lookup["adsReturned"]
        reports.append(
            {
                "lookup": lookup,
                "finished": finished,
                "first_check": entry not in seen,
                "fetched": len(ads),
                "unseen": [ad for ad in ads if ad["creativeId"] not in known],
            }
        )
        if finished:
            updated[entry] = sorted({*seen.get(entry, []), *(ad["creativeId"] for ad in ads)})
    return reports, updated


def print_report(report):
    lookup, unseen = report["lookup"], report["unseen"]
    _cli.show(f"\n{lookup['entry']}: {lookup['status']}. {lookup['reason']}")
    if not report["finished"]:
        _cli.show("  NOT CHECKED IN FULL: there may be ads this run did not get.")
        if unseen:
            _cli.show(f"  {len(unseen)} of the ads that did arrive were not seen before:")
    elif lookup["status"] == "empty":
        _cli.show("  The site reports no ads for these filters.")
    elif report["first_check"]:
        _cli.show(f"  First check of this entry, {len(unseen)} ads not seen before:")
    elif unseen:
        _cli.show(f"  {len(unseen)} of the {report['fetched']} ads fetched were not seen before:")
    else:
        _cli.show(f"  Nothing new among the {report['fetched']} ads fetched.")
    for ad in unseen:
        _cli.print_ad(ad)
    if report["finished"] and "maxAdsPerAdvertiser" in lookup["reason"]:
        _cli.show("  The maximum was reached. Ads beyond it were not checked: raise --max-ads to go further.")


def main(argv=None):
    parser = _cli.new_parser(__doc__)
    parser.add_argument("advertisers", nargs="+", help="domains, advertiser IDs, names or pasted links")
    parser.add_argument(
        "--state",
        default="seen_ads.json",
        help="file that keeps the IDs of ads already seen; use one file per region (default: %(default)s)",
    )
    _cli.add_common_options(parser)
    args = parser.parse_args(argv)

    seen = load_seen(args.state)
    if not args.dry_run:
        _cli.check_writable(args.state)
    result = _cli.run(args, args.advertisers, max_ads_per_advertiser=args.max_ads)
    if result is None:
        return 0

    _cli.print_run_problem(result)
    reports, updated = compare(result, seen)
    for report in reports:
        print_report(report)
    save_seen(updated, args.state)
    # A report is stricter than the lookup's status: it also needs every row.
    return _cli.exit_code(result) if all(report["finished"] for report in reports) else 1


if __name__ == "__main__":
    _cli.start(main)
