"""Write a starting llms.txt from a site's own sitemap, titles and descriptions (the form at llmstxt.org)."""

from __future__ import annotations

import urllib.parse
from typing import Dict, List, Tuple

from . import net, page as pages
from .sitecheck import _bare, _site_name, named_sitemaps, read_sitemaps
from . import robots as robotstxt

SECTION_NAMES = {
    "": "Main pages", "blog": "Blog", "docs": "Docs", "doc": "Docs", "compare": "Comparisons", "vs": "Comparisons",
    "alternatives": "Comparisons", "pricing": "Pricing", "products": "Products", "product": "Products",
    "services": "Services", "guides": "Guides", "help": "Help", "support": "Help", "about": "About",
    "customers": "Customers", "case-studies": "Case studies", "features": "Features", "use-cases": "Use cases",
}


def generate(target: str, max_pages: int = 60, timeout: float = 15.0) -> Tuple[str, dict]:
    """(the file's text, what it was made from). Pages are read shallowest first, up to `max_pages`."""
    parsed = urllib.parse.urlparse(target if "://" in target else f"https://{target}")
    origin = f"{parsed.scheme}://{parsed.netloc}"
    home_url = origin + (parsed.path or "/")
    first = net.fetch_all([home_url, f"{origin}/robots.txt"], timeout=timeout)
    home, robots_file = first[home_url], first[f"{origin}/robots.txt"]
    home_page = pages.read(home.body) if home.status == 200 else pages.Page()
    robots = robotstxt.parse(robots_file.body) if robots_file.status == 200 and not robots_file.looks_like_html() else robotstxt.Robots()
    named, _ = named_sitemaps(robots, robots_file.final_url or f"{origin}/robots.txt")
    sitemaps = read_sitemaps(named or [f"{origin}/sitemap.xml"], timeout=timeout, max_files=10)

    host = urllib.parse.urlparse(home.final_url or home_url).hostname or parsed.hostname or ""
    urls: List[str] = []
    listed = set()  # a large site lists hundreds of thousands of pages, so "seen before" is asked of a set
    for loc in sitemaps["locs"] or [urllib.parse.urljoin(home_url, href) for href, _ in home_page.anchors]:
        try:
            url = urllib.parse.urlparse(loc)
        except ValueError:
            continue  # not an address
        if url.scheme in ("http", "https") and _bare(url.hostname or "") == _bare(host):
            clean = urllib.parse.urlunparse((url.scheme, url.netloc, url.path, "", "", ""))
            if clean not in listed and clean.rstrip("/") != (home.final_url or home_url).rstrip("/"):
                listed.add(clean)
                urls.append(clean)
    urls.sort(key=lambda u: (len([s for s in urllib.parse.urlparse(u).path.split("/") if s]), u))
    chosen = urls[:max_pages]
    fetched = net.fetch_all(chosen, timeout=timeout)

    sections: Dict[str, List[str]] = {}
    for url in chosen:
        got = fetched[url]
        if got.status != 200:
            continue
        p = pages.read(got.body)
        if p.noindex(got.headers.get("x-robots-tag", "")):
            continue
        segments = [s for s in urllib.parse.urlparse(url).path.split("/") if s]
        key = segments[0].lower() if len(segments) > 1 else ""
        title = (p.headings["h1"][0] if p.headings["h1"] else p.title) or url
        description = p.meta.get("description", "").strip()
        line = f"- [{title.strip()}]({url})" + (f": {description}" if description else "")
        sections.setdefault(key, []).append(line)

    name = _site_name(home_page, home.final_url or home_url)
    out = [f"# {name}", ""]
    summary = home_page.meta.get("description", "").strip()
    if summary:
        out += [f"> {summary}", ""]
    for key in sorted(sections, key=lambda k: (k != "", k)):
        out += [f"## {SECTION_NAMES.get(key, key.replace('-', ' ').capitalize())}", ""] + sections[key] + [""]
    made_from = {"pagesInSitemap": len(urls), "pagesRead": len(chosen), "pagesListed": sum(len(v) for v in sections.values())}
    return "\n".join(out).rstrip() + "\n", made_from
