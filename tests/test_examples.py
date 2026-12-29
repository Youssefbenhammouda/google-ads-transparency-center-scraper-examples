import csv
import json

import jsonschema
import pytest
from conftest import ads_for, load, lookup

import _cli

NIKE = "AR18378488041124659201"
LINK = f"https://adstransparency.google.com/advertiser/{NIKE}"
CSV, NAME, DATES, WATCH = "01_competitor_ads_to_csv", "02_name_then_ids", "03_date_window", "04_new_ads_watch"

INPUTS = [
    (CSV, ["nike.com", LINK, "--region", "FR"], {"advertisers": ["nike.com", LINK], "region": "FR"}),
    (NAME, ["find", "Nike"], {"advertisers": ["Nike"], "maxAdsPerAdvertiser": 1}),
    (NAME, ["fetch", NIKE, "--max-ads", "50"], {"advertisers": [NIKE], "maxAdsPerAdvertiser": 50}),
    (
        DATES,
        ["nike.com", "--from", "2026-12-01", "--to", "2026-12-10"],
        {"advertisers": ["nike.com"], "dateFrom": "2026-12-01", "dateTo": "2026-12-10"},
    ),
    (WATCH, ["nike.com", "adidas.com"], {"advertisers": ["nike.com", "adidas.com"]}),
]


@pytest.fixture(autouse=True)
def in_empty_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


@pytest.mark.parametrize(("name", "argv", "expected"), INPUTS)
def test_dry_run_prints_valid_input_and_starts_nothing(example, use_client, capsys, tmp_path, name, argv, expected):
    client = use_client()
    assert example(name).main([*argv, "--dry-run"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed == {"maxAdsPerAdvertiser": 20, "maxAdvertisersPerName": 1} | expected
    schema = load("input_schema.json")
    jsonschema.validate(printed, schema)
    assert set(printed) <= set(schema["properties"])
    assert client.started == []
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(("name", "argv", "expected"), INPUTS)
def test_real_run_sends_the_same_input_and_the_limit(example, use_client, capsys, name, argv, expected):
    client = use_client(summary=[])
    example(name).main([*argv, "--max-charge", "0.07"])
    [started] = client.started
    assert started["run_input"] == {"maxAdsPerAdvertiser": 20, "maxAdvertisersPerName": 1} | expected
    assert str(started["max_total_charge_usd"]) == "0.07"


@pytest.mark.parametrize("status", ["complete", "partial", "blocked", "empty", "not_found"])
@pytest.mark.parametrize(
    ("name", "argv"),
    [(CSV, ["x.com"]), (NAME, ["find", "X"]), (DATES, ["x.com", "--from", "2026-12-01"]), (WATCH, ["x.com"])],
)
def test_every_example_reports_each_status(example, use_client, capsys, name, argv, status):
    use_client(summary=[lookup(status, "x.com")])
    code = example(name).main(argv)
    out = capsys.readouterr().out
    assert f"x.com: {status}" in out
    assert f"Reason for {status}." in out
    assert code == (0 if status in ("complete", "empty") else 1)


def test_csv_has_one_row_per_ad(example, use_client, capsys, tmp_path):
    ads = ads_for("nike.com")
    ads[0]["advertiserName"] = 'Café "Été", SA'
    use_client(ads=ads, summary=[lookup("complete", adsReturned=4)])
    assert example(CSV).main(["nike.com", "--output", "out.csv"]) == 0
    with open("out.csv", encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    assert [row["creativeId"] for row in rows] == [ad["creativeId"] for ad in ads]
    assert rows[0]["advertiserName"] == 'Café "Été", SA'
    assert rows[1]["imageUrl"] == ""  # null in the dataset
    assert "Warning" not in capsys.readouterr().out


def test_missing_rows_are_reported(example, use_client, capsys):
    use_client(ads=ads_for("nike.com"), summary=[lookup("complete", adsReturned=10)])
    example(CSV).main(["nike.com"])
    assert "read 4 rows, but the summary counts 10" in capsys.readouterr().out


def test_unwritable_output_stops_before_the_paid_run(example, use_client):
    client = use_client(summary=[])
    with pytest.raises(OSError):
        example(CSV).main(["nike.com", "--output", "missing/out.csv"])
    assert client.started == []


def test_check_writable_keeps_an_existing_file(tmp_path):
    path = tmp_path / "kept.txt"
    path.write_text("content")
    _cli.check_writable(path)
    assert path.read_text() == "content"


def test_name_lookup_prints_the_matches(example, use_client, capsys):
    record = lookup("complete", "Nike", entryType="name", matchesMayBeIncomplete=True)
    record["matchedAdvertisers"][0]["country"] = "NL"
    use_client(summary=[record])
    example(NAME).main(["find", "Nike"])
    out = capsys.readouterr().out
    assert f"{NIKE}  NL  Nike Retail BV" in out
    assert "There may be more matches" in out


def test_fetch_takes_only_ids(example, use_client):
    client = use_client(summary=[])
    with pytest.raises(SystemExit):
        example(NAME).main(["fetch", "Nike"])
    assert client.started == []


def test_date_window_counts_formats(example, use_client, capsys):
    ads = ads_for("nike.com")
    ads[0]["format"] = "video"
    use_client(ads=ads, summary=[lookup("partial", adsReturned=4)])
    assert example(DATES).main(["nike.com", "--from", "2026-12-01"]) == 1
    out = capsys.readouterr().out
    assert "text: 3" in out and "video: 1" in out
    assert "not whole" in out


def seen_file():
    with open("seen_ads.json", encoding="utf-8") as file:
        return json.load(file)


def test_watch_reports_only_unseen_ads(example, use_client, capsys):
    ads = ads_for("nike.com")
    ids = [ad["creativeId"] for ad in ads]
    watch = example(WATCH)

    use_client(ads=ads[:3], summary=[lookup("complete", adsReturned=3)])
    assert watch.main(["nike.com"]) == 0
    assert "First check" in capsys.readouterr().out
    assert seen_file() == {"nike.com": sorted(ids[:3])}

    use_client(ads=ads, summary=[lookup("complete", adsReturned=4)])
    watch.main(["nike.com"])
    out = capsys.readouterr().out
    assert "1 of the 4 ads fetched" in out
    assert ids[3] in out and not any(old in out for old in ids[:3])

    use_client(ads=ads, summary=[lookup("complete", adsReturned=4)])
    watch.main(["nike.com"])
    assert "Nothing new among the 4" in capsys.readouterr().out


@pytest.mark.parametrize("status", ["partial", "blocked", "not_found"])
def test_watch_leaves_unfinished_lookups_alone(example, use_client, capsys, status):
    before = {"nike.com": ["CR1"]}
    with open("seen_ads.json", "w") as file:
        json.dump(before, file)
    ads = ads_for("nike.com", 2) if status == "partial" else []
    other = ads_for("adidas.com")[3:]
    use_client(
        ads=ads + other,
        summary=[lookup(status, adsReturned=len(ads)), lookup("complete", "adidas.com", adsReturned=1)],
    )
    assert example(WATCH).main(["nike.com", "adidas.com"]) == 1
    out = capsys.readouterr().out
    assert f"nike.com: {status}. Reason for {status}." in out
    assert "NOT CHECKED IN FULL" in out
    assert "Nothing new" not in out
    assert all(ad["creativeId"] in out for ad in ads)
    assert seen_file() == before | {"adidas.com": [other[0]["creativeId"]]}


def test_watch_does_not_trust_a_lookup_with_missing_rows(example, use_client, capsys):
    use_client(ads=[], summary=[lookup("complete", adsReturned=4)])
    assert example(WATCH).main(["nike.com"]) == 1
    assert "NOT CHECKED IN FULL" in capsys.readouterr().out
    assert seen_file() == {}


def test_watch_keeps_seen_ads_when_a_lookup_is_empty(example, use_client, capsys):
    with open("seen_ads.json", "w") as file:
        json.dump({"nike.com": ["CR1"]}, file)
    use_client(summary=[lookup("empty")])
    assert example(WATCH).main(["nike.com"]) == 0
    assert "reports no ads" in capsys.readouterr().out
    assert seen_file() == {"nike.com": ["CR1"]}


def test_watch_says_when_the_maximum_was_reached(example, use_client, capsys):
    recorded = load("run-summary-complete.json")[0]["reason"]
    use_client(ads=ads_for("nike.com"), summary=[lookup("complete", adsReturned=4, reason=recorded)])
    example(WATCH).main(["nike.com"])
    assert "Ads beyond it were not checked" in capsys.readouterr().out


@pytest.mark.parametrize("content", ["{", "[]", '{"nike.com": 1}'])
def test_watch_refuses_a_foreign_state_file_before_the_paid_run(example, use_client, content):
    client = use_client(summary=[])
    with open("seen_ads.json", "w") as file:
        file.write(content)
    with pytest.raises(ValueError, match="seen_ads.json"):
        example(WATCH).main(["nike.com"])
    assert client.started == []


@pytest.mark.parametrize("content", ['{"nike.com": [{}]}', '{"nike.com": ["CR1", 2]}', "", "\xff"])
def test_watch_refuses_a_damaged_state_file_before_the_paid_run(example, use_client, content):
    client = use_client(summary=[])
    with open("seen_ads.json", "w", encoding="latin-1") as file:
        file.write(content)
    with pytest.raises(ValueError, match="seen_ads.json is damaged.*No run was started"):
        example(WATCH).main(["nike.com"])
    assert client.started == []


def test_watch_refuses_a_state_file_it_cannot_read(example, use_client, tmp_path):
    client = use_client(summary=[])
    (tmp_path / "seen_ads.json").mkdir()
    with pytest.raises(ValueError, match="seen_ads.json cannot be read.*No run was started"):
        example(WATCH).main(["nike.com"])
    assert client.started == []


def test_watch_does_not_repeat_an_ad_seen_under_another_entry(example, use_client, capsys):
    old, new = ads_for("www.nike.com", 2)
    with open("seen_ads.json", "w") as file:
        json.dump({"nike.com": [old["creativeId"]]}, file)
    use_client(ads=[old, new], summary=[lookup("complete", "www.nike.com", adsReturned=2)])
    assert example(WATCH).main(["www.nike.com"]) == 0
    out = capsys.readouterr().out
    assert old["creativeId"] not in out
    assert new["creativeId"] in out


@pytest.mark.parametrize("run_status", ["FAILED", "ABORTED", "TIMED-OUT"])
@pytest.mark.parametrize("summary", [[], [lookup("complete", "x.com")]], ids=["no lookups", "complete"])
@pytest.mark.parametrize(
    ("name", "argv"),
    [(CSV, ["x.com"]), (NAME, ["find", "X"]), (DATES, ["x.com", "--from", "2026-12-01"]), (WATCH, ["x.com"])],
)
def test_a_run_that_did_not_succeed_is_a_failure(example, use_client, capsys, name, argv, summary, run_status):
    use_client(summary=summary, run_status=run_status)
    assert example(name).main(argv) == 1
    out = capsys.readouterr().out
    assert f"ended as {run_status}." in out
    assert "may still have been charged" in out
