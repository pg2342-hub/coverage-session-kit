# Coverage session kit

Demo page: https://pranavgudise.dev/coverage-session-kit/

Turns an industrials coverage team's live deals into ready-to-run onboarding sessions for an AI research tool. For each announced deal it prepares the questions a banker would ask, gets Claude's answers, and puts an answer in the kit only when code can trace every number in it to the SEC filing.

## What it found

_Filled in from the recorded runs._

## Data

- Deals: acquisitions announced by US-listed industrials companies, found with SEC EDGAR full-text search. For each one, the buyer's announcement press release (Exhibit 99.1 to its Form 8-K).
- Buyer facts: revenue, operating income, net income, cash and long-term debt from the buyer's XBRL company facts, using only filings made on or before the announcement date.
- Nothing is synthetic. The sample banker questions are written for the build.

## How it works

- `scripts/fetch_data.py` pulls each release and the buyer's facts from EDGAR (GitHub Actions, `fetch-data.yml`).
- `src/kit/model.py` defines the four session questions and the request: the deal's source pack goes in a cached block, and Claude returns structured JSON in which every number carries its source (an exact quote, a filing fact, or a formula over other numbers).
- `scripts/record.py` sends every deal and question through the Message Batches API, three runs each (GitHub Actions, `live.yml`, with the API key as a repository secret).
- `src/kit/check.py` checks every answer: quotes must appear in the release, numbers must appear in their quotes, filing facts must match, formulas must compute, and the answer text may hold no number without a checked source.
- `scripts/report.py` writes `docs/data.json`; `scripts/build_page.py` builds the demo page.

## Run it yourself

Python 3.12. The checks and the page use the recorded runs and need no API key.

```
pip install -e ".[dev]"
pytest -q
python scripts/report.py
python scripts/build_page.py
```
