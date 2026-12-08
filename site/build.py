"""Build the project's website (GitHub Pages) into a folder.

    python site/build.py _site

The front page is site/index.html. The two example reports are made here by the tool itself, from the files in
examples/, so the live pages always show what the current code produces. A report is written to be private
(it carries noindex and no share card); these two are public examples, so their copies get a share card and
may be indexed.
"""

from __future__ import annotations

import html
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "marsell-aeo" / "scripts"))

from marsell_aeo import cli  # noqa: E402

BASE = "https://marsell-official.github.io/marsell-aeo/"
PRIVATE = '<meta name="robots" content="noindex">'

REPORTS = [
    {
        "path": "getmarsell",
        "args": ["--site", "examples/getmarsell.com/site.json", "--answers", "examples/getmarsell.com/answers.json"],
        "title": "Marsell's own AI answer audit, 5 December 2026",
        "description": "Recommended in 0 of 48 buyer answers, with 3 wrong facts said about us. The whole report, published as it came out.",
    },
    {
        "path": "demo",
        "args": ["--site", "examples/demo-site/site.json"],
        "title": "A site that fails the AI crawl check",
        "description": "A made-up coffee roaster whose site shuts AI answer engines out, and the report that says how to fix it.",
    },
]


def share_card(page: dict) -> str:
    url = f"{BASE}{page['path']}/"
    tags = [
        f'<link rel="canonical" href="{url}">',
        f'<meta name="description" content="{html.escape(page["description"])}">',
        '<meta property="og:type" content="article">',
        '<meta property="og:site_name" content="marsell-aeo">',
        f'<meta property="og:url" content="{url}">',
        f'<meta property="og:title" content="{html.escape(page["title"])}">',
        f'<meta property="og:description" content="{html.escape(page["description"])}">',
        f'<meta property="og:image" content="{BASE}og.png">',
        '<meta property="og:image:width" content="1280">',
        '<meta property="og:image:height" content="640">',
        '<meta name="twitter:card" content="summary_large_image">',
    ]
    return "".join(tags)


def build(out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    shutil.copy(ROOT / "site" / "index.html", out / "index.html")
    shutil.copy(ROOT / "assets" / "social-preview.png", out / "og.png")
    (out / ".nojekyll").write_text("", encoding="utf-8")  # the folder is served as it is
    for page in REPORTS:
        target = out / page["path"] / "index.html"
        target.parent.mkdir()
        args = [str(ROOT / a) if a.startswith("examples/") else a for a in page["args"]]
        code = cli.main(["report", *args, "-o", str(target), "-q"])
        if code != 0 or not target.exists():
            raise SystemExit(f"The report for {page['path']} was not written (exit {code}).")
        text = target.read_text(encoding="utf-8")
        if PRIVATE not in text:
            raise SystemExit("The report's head has changed: the noindex tag this script replaces is gone.")
        target.write_text(text.replace(PRIVATE, share_card(page), 1), encoding="utf-8")
    pages = [BASE] + [f"{BASE}{page['path']}/" for page in REPORTS]
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{url}</loc></url>\n" for url in pages)
        + "</urlset>\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "_site").resolve())
    print("Built.")
