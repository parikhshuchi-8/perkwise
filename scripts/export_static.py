from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


PAGES = {
    "index.html": ROOT / "templates" / "index.html",
    "learn.html": ROOT / "templates" / "learn.html",
    "survey.html": ROOT / "templates" / "survey.html",
    "results.html": ROOT / "templates" / "results.html",
}


def rewrite_links(html):
    replacements = {
        'href="/static/styles.css"': 'href="static/styles.css"',
        'src="/static/app.js"': 'src="static/app.js"',
        'href="/learn"': 'href="learn.html"',
        'href="/survey"': 'href="survey.html"',
        'href="/results"': 'href="results.html"',
        'href="/"': 'href="index.html"',
    }
    for old, new in replacements.items():
        html = html.replace(old, new)
    return html


def export_static_site():
    DOCS.mkdir(exist_ok=True)
    (DOCS / "static").mkdir(exist_ok=True)
    for output_name, source in PAGES.items():
        html = rewrite_links(source.read_text())
        (DOCS / output_name).write_text(html)

    shutil.copyfile(ROOT / "static" / "styles.css", DOCS / "static" / "styles.css")
    shutil.copyfile(ROOT / "static" / "cards.json", DOCS / "static" / "cards.json")
    shutil.copyfile(ROOT / "static" / "live_offers.json", DOCS / "static" / "live_offers.json")
    shutil.copyfile(ROOT / "static" / "static_app.js", DOCS / "static" / "app.js")
    (DOCS / ".nojekyll").write_text("")


if __name__ == "__main__":
    export_static_site()
    print(f"Exported static site to {DOCS}")
