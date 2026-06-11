# Publishing Perkwise

## Recommended public setup

Create a new public GitHub repository for this project, for example:

`perkwise`

That keeps this app separate from a personal profile repository and gives it a clean project URL:

`https://parikhshuchi-8.github.io/perkwise/`

You can also use the existing `parikhshuchi-8/shuchi-parikh8` repository, but then the project URL would be:

`https://parikhshuchi-8.github.io/shuchi-parikh8/`

## Why there are two versions

GitHub Pages can host static HTML, CSS, and JavaScript. It cannot run the Flask/Python backend.

This project therefore includes:

- Flask app: richer local/backend version with SQLite offer history and review queue.
- Static export in `docs/`: GitHub Pages version that visitors can use in their browser.

## Files that matter for GitHub Pages

- `docs/index.html`
- `docs/learn.html`
- `docs/survey.html`
- `docs/results.html`
- `docs/static/styles.css`
- `docs/static/app.js`
- `docs/static/cards.json`
- `docs/static/live_offers.json`

The workflow in `.github/workflows/pages.yml` refreshes offers, rebuilds `docs/`, and deploys Pages every 6 hours.

## Push to GitHub

From the project folder:

```bash
git init
git add .
git commit -m "Add Perkwise credit card optimizer"
git branch -M main
git remote add origin https://github.com/parikhshuchi-8/perkwise.git
git push -u origin main
```

If you use the existing `shuchi-parikh8` repo instead, change the remote URL:

```bash
git remote add origin https://github.com/parikhshuchi-8/shuchi-parikh8.git
```

## Enable GitHub Pages

In the GitHub repository:

1. Go to Settings.
2. Go to Pages.
3. Under Build and deployment, choose GitHub Actions.
4. Go to Actions.
5. Run `Refresh offers and publish Pages` manually the first time.

After it finishes, GitHub will show the public site URL in the Pages settings and in the workflow summary.

## Local refresh and export

Before pushing, you can refresh and export manually:

```bash
python3 scripts/update_offers.py
python3 scripts/export_static.py
```

## Backend version

The full Flask version can still be deployed later to Render, Railway, Fly.io, or another app host if you want the SQLite review page and server APIs available publicly.
