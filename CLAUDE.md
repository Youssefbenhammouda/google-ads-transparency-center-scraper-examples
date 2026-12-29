# Python examples for the Google Ads Transparency Center Scraper

Small scripts that run the paid Apify Actor `youssefb/google-ads-transparency-center-scraper`
through Apify's API and read its results. The Actor's code is not here. Its page is the authority on
its input, output and prices: https://apify.com/youssefb/google-ads-transparency-center-scraper

## Layout

| Path | Holds |
|---|---|
| `adsfetch.py` | `build_input` (checks and builds the Actor's input), `fetch_ads` (starts a run, waits, returns ads and summary), `is_finished`, `redact` |
| `examples/_cli.py` | Shared options, `--dry-run`, printing, exit codes, error handling |
| `examples/01_` to `04_` | One script per use, each with `main(argv)` |
| `tests/conftest.py` | `FakeClient`, the stand-in for the Apify client |
| `tests/fixtures/` | Recorded dataset rows and summaries, and the Actor's input schema |

## Install, test, run

Python 3.11 or newer.

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt    # .venv/bin/python on macOS and Linux
.venv/Scripts/python -m pytest -q
.venv/Scripts/python examples/01_competitor_ads_to_csv.py nike.com --dry-run
```

Without `--dry-run` an example starts a run that costs money and needs `APIFY_TOKEN` in the
environment. Do not start one unless the owner of the token asked for it.

## Rules to keep

- The request that starts a run is sent once, by a client with `max_retries=0`: each repeat could
  start another paid run. Reads keep the client's default retries. A caller's own `client` is used
  as given. Only when the outcome of the start is unknown does the error say a run may have started.
- Every run gets a spending limit. The default stays at 0.50 USD or less, and maximums stay small.
- `RUN_SUMMARY` is always read. `complete` and `empty` are finished; `partial`, `blocked` and
  `not_found` are not. An unfinished lookup is never shown as "no ads" or "nothing new".
- The watch changes its file only for lookups that finished.
- `complete` can also mean that the maximum was reached, so more ads may exist. Say so in output.
- Check files before the paid run (`check_writable`, `load_seen`), so a paid result is not lost.
- `--dry-run` prints only the input on stdout. Everything else goes to stderr.
- The token is read from the environment, and never printed, logged or stored. A token with
  whitespace or control characters is refused before the client gets it, because the HTTP library
  quotes a header it cannot send. `fetch_ads` turns client and network errors into `AdsFetchError`
  without their cause, and any error text goes through `redact`. An answer that cannot be read is
  reported by the error's type name only, because its text can quote part of the answer.
- Examples print results with `_cli.show`, not `print`, so server text goes through `redact` too.
- An example never ends in a traceback: `_cli.start` turns every error into a short message.
- A run that did not end as `SUCCEEDED` gives a non-zero exit code, whatever its lookups say.
- Tests never leave the machine. `FakeClient` checks each call against the signatures of the
  installed `apify-client`, so a changed method fails the tests. `tests/test_token.py` uses the real
  client against 127.0.0.1.
- Examples use companies as advertisers, never private individuals.

## apify-client

Pinned to 3.6.1. Calls in use: `actor().start(run_input=, max_total_charge_usd=)` with a `Decimal`,
`run().wait_for_finish()`, `key_value_store().get_record()` (a dict with `value`, or None) and
`dataset().iterate_items()`. Runs are objects with snake_case attributes. `start` and
`wait_for_finish` are used instead of `call` so that the run ID is shown before the wait.

## Changing the README

Every statement about the Actor must match the Actor's page. Prices are copied from there. Keep the
sentence that says who made the Actor and that it is paid. Link only to the Actor's page, Apify's
documentation and the Transparency Center, with no affiliate links. Plain English, short sentences.

## Known limits

- The CSV example does not ask for `include_details`, and its columns leave those fields out.
- The watch keys its file by the entry as typed. `nike.com` and `www.nike.com` are two entries in it,
  but an ad seen under either is not reported again.
