# Coverage session kit

Demo page: https://pranavgudise.dev/coverage-session-kit/

Turns an industrials coverage team's live deals into ready-to-run onboarding sessions for an AI research tool. For each announced deal it prepares the questions a banker would ask, gets Claude's answers, and puts an answer in the kit only when code can trace every number in it to the SEC filing.

## What it found

Ten acquisitions announced by US-listed industrials companies between July 31 and December 3, 2026, four session questions each (deal snapshot, size against the buyer, what they paid, client call angle), three runs per question with claude-opus-5-5:

- **36 of 40** session questions passed every check on all three runs and go in the kit.
- **843 of 847** numbers traced to an exact quote in the release, a buyer filing fact, or a formula over traced numbers.
- **5 of 120** answers were held back: a $52.00 per-share conversion price recorded as $52 million, a quote with a word the release does not have, a margin built on a table cell with no unit, and two answers that used stake percentages (65% and 100%) without a quote. Each held question passed on at least one other run.

Only 5 of the 10 releases state an EBITDA multiple. For the rest, the kit works from the sales or EBITDA figures the release does give and says what is missing; Distribution Solutions Group's release gives no price at all, and the answers say so instead of estimating one.

Model spend for every recorded run, pilot included, was $3.09 through the Message Batches API.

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
