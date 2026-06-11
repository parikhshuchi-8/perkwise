# Perkwise Prototype

A Flask prototype for a credit-card fit tool that combines modeled eligibility, lifestyle/spending optimization, and a scraped offer layer for welcome bonuses, flash promos, and expiring benefits.

## Run locally

```bash
cd cardcompass_prototype
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000

## Refresh offer data

Run the public-page scraper before starting the app, or on a schedule:

```bash
python3 scripts/update_offers.py
```

The scraper reads `static/cards.json`, fetches each card source URL, writes `static/live_offers.json`, and stores scrape history in `data/offers.sqlite3`. The Flask app automatically uses database-backed offers when available, then falls back to `live_offers.json`.

For a constantly updated local prototype, schedule the command with cron or a deployment scheduler. Example hourly cron:

```bash
0 * * * * cd /path/to/cardcompass_prototype && python3 scripts/update_offers.py
```

## Pages

- `/` landing page
- `/learn` context page for new credit card applicants
- `/survey` survey form
- `/results` gated dashboard page after survey submission
- `/api/cards` current card and demo offer dataset
- `/api/offers` latest scraped offer feed
- `/api/offers/refresh` local POST endpoint to refresh offers
- `/api/recommendations` backend scoring endpoint with first-year offer optimization
- `/admin/offers` local offer review queue for low-confidence scrapes

## Public publishing

See `DEPLOY.md`.

This project includes a GitHub Pages-friendly static export in `docs/`. GitHub Pages cannot run Flask/Python, so the public Pages version uses browser-side scoring with `docs/static/cards.json` and `docs/static/live_offers.json`. The Flask version remains the richer backend version with SQLite history and review tooling.

## Prototype notes

- This is not financial advice and not a real pre-approval engine.
- It does not collect SSN, DOB, legal name, address, or bank information.
- Modeled eligibility is not issuer pre-approval or prequalification.
- Card facts, benefits, offer values, expiration dates, fees, and issuer rules must be revalidated before launch.
- The scraper uses public card pages only. It does not scrape logged-in, targeted, referral-only, or private offers.
- Scraper output includes source URLs, last-checked dates, confidence notes, raw text excerpts, and fallback behavior when a page cannot be parsed cleanly.
- The `current_offer` fields in `static/cards.json` remain fallback data. `static/live_offers.json` is used when available.
- The dataset is intentionally stored in `static/cards.json` so it can later be replaced with a production database or third-party card API.

## Working brand

Perkwise is the current working name. It is short, one word, and keeps the product focused on making wiser use of card perks, welcome offers, and timing.

## Next build step

Add manual approve/reject controls for the review queue and replace modeled eligibility with issuer-hosted prequalification links or an authorized partner API. Avoid claiming definitive pre-approval unless the issuer or an authorized provider returns that result.
