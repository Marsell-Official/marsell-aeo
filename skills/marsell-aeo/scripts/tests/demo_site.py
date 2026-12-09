#!/usr/bin/env python3
"""A small website with the problems this tool finds most often, served from this computer.

    python demo_site.py            # serves http://127.0.0.1:8765
    python ../aeo.py check http://127.0.0.1:8765

What is wrong with it, on purpose:
  - a "block AI bots" setting wrote robots.txt rules that also shut out the AI search crawlers;
  - the firewall answers requests in Claude's name with a challenge page;
  - the pricing page is an empty shell until its scripts run;
  - the about page is marked noindex;
  - every sitemap entry carries the same date;
  - nothing in the structured data says who the business is.

The tests start the same site on a free port (see test_check.py). Two more made-up roasters live here for the
side-by-side page (`compare`): HARBOR, which gets nearly everything right, and TINCUP, which is in between.
`start(site=HARBOR)` serves one of them, and so does `python demo_site.py 8766 harbor`.
"""

from __future__ import annotations

import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROBOTS = """# Managed by the site builder. "Block AI bots" is ON.
User-agent: *
Disallow: /admin
Disallow: /cart

User-agent: GPTBot
User-agent: ClaudeBot
User-agent: CCBot
User-agent: OAI-SearchBot
User-agent: PerplexityBot
User-agent: Google-Extended
Disallow: /

Sitemap: {origin}/sitemap.xml
"""

FILLER = "We roast in small batches every Tuesday and ship the same week. " * 30


def page(title: str, body: str, head: str = "") -> str:
    nav = '<nav><a href="/">Home</a> <a href="/pricing">Pricing</a> <a href="/about">About</a> <a href="/blog">Blog</a></nav>'
    return f"<!doctype html><html lang=\"en\"><head><title>{title}</title>{head}</head><body>{nav}{body}</body></html>"


PAGES = {
    "/": page("Northside Coffee Roasters", f"<h1>Coffee, roasted on Tuesdays</h1><p>{FILLER}</p>"),
    "/pricing": page("Plans", '<div id="root"></div><script src="/app.js"></script>'),
    "/about": page("About us", f"<h1>About Northside</h1><p>{FILLER}</p>", '<meta name="robots" content="noindex">'),
    "/blog": page(
        "Blog", f"<h1>The roasting log</h1><p>{FILLER}</p>",
        '<meta name="description" content="Notes from the roastery."><script type="application/ld+json">{"@context":"https://schema.org","@type":"Blog","name":"The roasting log"}</script>',
    ),
}

CHALLENGE = "<!doctype html><html><head><title>Just a moment...</title></head><body><h1>Checking your browser before accessing the site.</h1></body></html>"

# The site this file has always served: the one that fails.
NORTHSIDE = {"robots": ROBOTS, "pages": PAGES, "sitemap": True, "challenge": "Claude", "refuse": None, "llms": None}

# --- a rival that gets nearly everything right. Its one miss is the one most sites share: every sitemap date is the same.

HARBOR_FILLER = "Harbor Roasters sells whole-bean coffee by the bag and by subscription, roasted to order in Portland and shipped within two days. " * 12
HARBOR_DATA = (
    '<script type="application/ld+json">{"@context":"https://schema.org","@graph":['
    '{"@type":"Organization","name":"Harbor Roasters","url":"{origin}/","sameAs":["https://www.instagram.com/harborroasters","https://www.linkedin.com/company/harbor-roasters"]},'
    '{"@type":"Product","name":"Dockside Blend, 340 g","offers":{"@type":"Offer","price":"18.00","priceCurrency":"USD","availability":"https://schema.org/InStock"}}'
    "]}</script>"
)
HARBOR_QUESTIONS = (
    "<h2>How fresh is the coffee?</h2><p>Every bag is roasted after you order it and shipped within two days.</p>"
    "<h2>What does a subscription cost?</h2><p>$16 a bag, every two weeks, with free shipping.</p>"
    "<h2>Can I pause or cancel?</h2><p>Yes, at any time, from your account.</p>"
)
HARBOR = {
    "robots": "User-agent: *\nDisallow: /cart\n\nSitemap: {origin}/sitemap.xml\n",
    "pages": {
        "/": page(
            "Harbor Roasters: coffee roasted to order in Portland", f"<h1>Coffee, roasted the day you order it</h1><p>{HARBOR_FILLER}</p>{HARBOR_QUESTIONS}",
            '<meta name="description" content="Whole-bean coffee roasted to order in Portland, by the bag or by subscription."><link rel="canonical" href="{origin}/">' + HARBOR_DATA,
        ),
        "/pricing": page("Prices", f"<h1>Prices</h1><p>A 340 g bag is $18. A subscription is $16 a bag, every two weeks.</p><p>{HARBOR_FILLER}</p>", '<meta name="description" content="What a bag and a subscription cost.">'),
        "/about": page("About Harbor Roasters", f"<h1>About Harbor Roasters</h1><p>{HARBOR_FILLER}</p>", '<meta name="description" content="Who roasts the coffee, and where.">'),
        "/blog": page("The harbor log", f"<h1>The harbor log</h1><p>{HARBOR_FILLER}</p>", '<meta name="description" content="Notes on roasting and brewing.">'),
    },
    "sitemap": True, "challenge": None, "refuse": None,
    "llms": "# Harbor Roasters\n\n> Whole-bean coffee roasted to order in Portland.\n\n## Pages\n\n- [Prices]({origin}/pricing): what a bag and a subscription cost\n- [About]({origin}/about): who roasts the coffee\n",
}

# --- a rival in between: it lets every answer crawler in and shows its prices, and it publishes no sitemap and no
# structured data, and its firewall refuses Perplexity by name.

TINCUP_FILLER = "Tin Cup Coffee roasts single-origin beans in small lots and sends them out every Friday. " * 14
TINCUP = {
    "robots": "User-agent: *\nDisallow: /checkout\n\nUser-agent: GPTBot\nUser-agent: CCBot\nDisallow: /\n",
    "pages": {
        "/": page("Tin Cup Coffee", f"<h1>Single-origin coffee, sent on Fridays</h1><p>{TINCUP_FILLER}</p>", '<meta name="description" content="Single-origin coffee in small lots, roasted weekly.">'),
        "/pricing": page("Prices", f"<h1>Prices</h1><p>Every 250 g bag is $21, and shipping is $4.</p><p>{TINCUP_FILLER}</p>"),
        "/about": page("About", f"<h1>About Tin Cup</h1><p>{TINCUP_FILLER}</p>"),
        "/blog": page("Notes", f"<h1>Notes</h1><p>{TINCUP_FILLER}</p>"),
    },
    "sitemap": False, "challenge": None, "refuse": "PerplexityBot", "llms": None,
}


def sitemap(origin: str) -> str:
    paths = ["/", "/pricing", "/about", "/blog"] + [f"/blog/post-{n}" for n in range(1, 21)]
    urls = "".join(f"<url><loc>{origin}{path}</loc><lastmod>2026-11-26</lastmod></url>" for path in paths)
    return f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # quiet
        del format, args

    def _send(self, status: int, body: str, kind: str = "text/html; charset=utf-8") -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_GET(self) -> None:
        site = getattr(self.server, "site", NORTHSIDE)
        origin = f"http://{self.headers.get('Host')}"
        path = self.path.split("?")[0]
        agent = self.headers.get("User-Agent", "")
        if path == "/robots.txt":
            return self._send(200, site["robots"].replace("{origin}", origin), "text/plain; charset=utf-8")
        if path == "/sitemap.xml" and site["sitemap"]:
            return self._send(200, sitemap(origin), "application/xml")
        if path == "/llms.txt" and site["llms"]:
            return self._send(200, site["llms"].replace("{origin}", origin), "text/plain; charset=utf-8")
        if site["challenge"] and site["challenge"] in agent:  # the firewall rule
            return self._send(403, CHALLENGE)
        if site["refuse"] and site["refuse"] in agent:
            return self._send(403, page("Forbidden", "<h1>403 Forbidden</h1>"))
        if path in site["pages"]:
            return self._send(200, site["pages"][path].replace("{origin}", origin))
        if path.startswith("/blog/post-"):
            return self._send(200, page("A post", f"<h1>A post</h1><p>{FILLER}</p>"))
        self._send(404, page("Not found", "<h1>Not found</h1>"))

    do_HEAD = do_GET


def start(port: int = 0, site: dict = NORTHSIDE) -> ThreadingHTTPServer:
    """Start a site on a background thread. `server.server_address[1]` is the port; `server.shutdown()` stops it."""
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.site = site  # type: ignore[attr-defined]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


SITES = {"northside": NORTHSIDE, "harbor": HARBOR, "tincup": TINCUP}

if __name__ == "__main__":
    # python demo_site.py [port] [northside | harbor | tincup]
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    which = sys.argv[2] if len(sys.argv) > 2 else "northside"
    if which not in SITES:
        raise SystemExit(f"No demo site is called {which}. There are: {', '.join(SITES)}.")
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.site = SITES[which]  # type: ignore[attr-defined]
    print(f"The demo site ({which}) is at http://127.0.0.1:{port}  (Ctrl+C stops it)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
