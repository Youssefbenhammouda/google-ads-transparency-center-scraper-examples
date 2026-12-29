# Google Ads Transparency Center Scraper: Python examples

Python scripts that get the ads a company runs on Google, as shown in the public [Google Ads Transparency Center](https://adstransparency.google.com), into a CSV file or your own code. They are for developers and automation builders.

I made the Actor these examples use. It is a paid Actor: you pay per ad returned.

The Actor is [youssefb/google-ads-transparency-center-scraper](https://apify.com/youssefb/google-ads-transparency-center-scraper). It runs on Apify, so you need an Apify account and an API token. The code in this repository is free to use under the MIT license.

## Quick start

You need Python 3.11 or newer. Get this repository, open its folder, and create a virtual environment in it.

macOS and Linux:

```
python3 -m venv .venv
source .venv/bin/activate
```

Windows PowerShell:

```
python -m venv .venv
.venv\Scripts\Activate.ps1
```

If PowerShell refuses to run the second command, run `Set-ExecutionPolicy -Scope Process RemoteSigned` and try again. It applies to that window only.

Then install the one dependency:

```
python -m pip install -r requirements.txt
```

Set `APIFY_TOKEN` to your token. Apify's documentation says [how to create one](https://docs.apify.com/account/api-tokens).

```
export APIFY_TOKEN="your token"      # macOS and Linux
$env:APIFY_TOKEN = "your token"      # Windows PowerShell
```

See what would be sent. This starts nothing and costs nothing:

```
python examples/01_competitor_ads_to_csv.py nike.com adidas.com --dry-run
```

Then start a real, paid run. It returns at most 20 ads for each domain:

```
python examples/01_competitor_ads_to_csv.py nike.com adidas.com
```

The ads are in `ads.csv`. The script also prints how each lookup went.

## The examples

| Script | What it does |
|---|---|
| `01_competitor_ads_to_csv.py` | Several domains or pasted Transparency Center links to one CSV file |
| `02_name_then_ids.py` | Lists the advertisers that match a company name, then fetches the ones you choose by ID |
| `03_date_window.py` | Ads shown in a date range, with a count per format |
| `04_new_ads_watch.py` | Reports only ads that its earlier runs have not seen |

```
python examples/02_name_then_ids.py find "Nike"
python examples/02_name_then_ids.py fetch AR18378488041124659201

python examples/03_date_window.py nike.com --from 2026-12-01 --to 2026-12-10

python examples/04_new_ads_watch.py nike.com adidas.com
```

Every script has `--help` and these options:

- `--dry-run` prints the input and starts nothing.
- `--max-ads` is the most ads for each advertiser or domain. The default is 20. `02 find` always asks for one ad.
- `--max-charge` is the spending limit of the run in USD. The default is 0.50.
- `--region` takes a two-letter country code. Without it you get ads shown anywhere.

A script ends with exit code 0 if the run succeeded and every lookup is `complete` or `empty`. It ends with another code if a lookup is `partial`, `blocked` or `not_found`, if the run failed, was aborted or timed out, or if an error stopped the script. Ads delivered before a run failed may still have been charged.

**About the watch.** It keeps the ad IDs it has seen in `seen_ads.json`. "Not seen before" means not seen by this script. It does not mean that the ad started today: see `firstShown` for that. If an advertiser has more ads than `--max-ads`, the ads beyond the maximum are not checked, and the script says so. A lookup that did not finish does not change the file, so its unseen ads are reported again next time. An ad seen with one `--region` is not reported as new for another one, so use a separate `--state` file for each region. Each run is a new paid run and pays for all the ads it returns, not only the unseen ones.

## Use it in your own code

```python
from adsfetch import fetch_ads

result = fetch_ads(["nike.com"], max_ads_per_advertiser=50, max_total_charge_usd="0.10")

for lookup in result.summary:
    print(lookup["entry"], lookup["status"], lookup["reason"])
for ad in result.ads:
    print(ad["format"], ad["firstShown"], ad["adUrl"])
```

`fetch_ads` also takes `region`, `date_from`, `date_to`, `formats`, `max_advertisers_per_name`, `include_details` and `proxy_configuration`. The Actor's page explains each of them. The defaults here are lower than the Actor's own: 20 ads for each advertiser instead of 200, and one advertiser for each name instead of 3.

`fetch_ads` sends the request that starts the run only once, because each repeat could start another paid run. If the answer to it is lost, the error says that a run may have started: check Apify Console before you try again. If you pass your own `client`, it is used as it is. Build it with `ApifyClient(token=..., max_retries=0)`, because by default `apify-client` repeats that request up to four times when it fails.

## What you get

One row per ad:

| Field | Meaning |
|---|---|
| `entry` | The entry that found the ad, as you typed or pasted it |
| `advertiserId`, `advertiserName` | The advertiser on the Transparency Center. The name can be null |
| `creativeId` | The ad's ID |
| `format` | `text`, `image` or `video`; `unknown` if the site gives a format the Actor does not know |
| `firstShown`, `lastShown` | First and last date the ad was shown, or null |
| `imageUrl`, `previewUrl` | Link to a ready image or to a preview script of the ad. Either can be null |
| `adUrl` | The ad's page on the Transparency Center |
| `inputRegionFilter` | The region you asked for, only if you set one. It is not the list of regions where the ad ran |
| `scrapedAt` | When the row was made, in UTC |

With `include_details`, rows also have `regions`, `variations` and `detailsFetched`. The CSV example does not ask for them.

## Read the summary first

Each run also has a summary with one entry per lookup. No ads in the result does not always mean that a company has no ads: Google may have blocked the lookup. The status tells you which it was, and `reason` says why.

| Status | Meaning |
|---|---|
| `complete` | Every page was read, or your maximum was reached, or the site ended the list at a count that fits its own estimate |
| `partial` | Some ads or details are missing, for example because requests failed midway or the run reached your spending limit |
| `blocked` | The site refused or gave no usable answer, and nothing was returned. It does not mean there are no ads |
| `empty` | The advertiser exists and the site reports no ads for your filters |
| `not_found` | No advertiser matched, or the entry cannot be looked up. For a domain or an ID, the site gives the same answer when it exists but never advertised |

## What it costs

One charge for each ad returned. The price depends on your Apify plan:

| Your Apify plan | 1,000 ads | One ad |
|---|---|---|
| Free | $1.43 | $0.00143 |
| Starter | $1.29 | $0.00129 |
| Scale | $1.14 | $0.00114 |
| Business | $1.00 | $0.00100 |

Apify also charges $0.00005 for each run that starts. Lookups that end `blocked`, `empty` or `not_found` are not charged per ad.

Prices are rounded and can change. The prices on [the Actor's page](https://apify.com/youssefb/google-ads-transparency-center-scraper) apply if they differ.

If a run reaches your spending limit, it stops, and the lookups it could not finish are `partial`.

## Limits

- **No ad text.** The site delivers ads as images or preview scripts. The text in them is not extracted, and images and videos are linked, not downloaded.
- **No keyword search.** The site finds advertisers by name and domain, not by words in an ad.
- **Age-restricted ads are missing.** The site shows them only to signed-in visitors, and the Actor never signs in.
- **Google can block a run.** Long lists and high maximums make it more likely. Start a new run later, with fewer entries or a lower maximum.
- **Totals are Google's estimates.** If far fewer ads arrive than the site estimated, the lookup is `partial`.
- **Old date ranges can come back empty,** even if ads ran then.

## Tests

The tests use recorded results and a stand-in for the Apify client. They need no token and start no run.

```
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

## Legal

Not affiliated with Google. The Actor collects only what the Transparency Center shows to the public. How you use the data is your own responsibility. Some advertisers are individuals, so follow the privacy rules that apply to you.
