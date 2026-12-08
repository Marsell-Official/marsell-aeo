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

The tests start the same site on a free port (see test_check.py).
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
        origin = f"http://{self.headers.get('Host')}"
        path = self.path.split("?")[0]
        agent = self.headers.get("User-Agent", "")
        if path == "/robots.txt":
            return self._send(200, ROBOTS.format(origin=origin), "text/plain; charset=utf-8")
        if path == "/sitemap.xml":
            return self._send(200, sitemap(origin), "application/xml")
        if "Claude" in agent:  # the firewall rule
            return self._send(403, CHALLENGE)
        if path in PAGES:
            return self._send(200, PAGES[path])
        if path.startswith("/blog/post-"):
            return self._send(200, page("A post", f"<h1>A post</h1><p>{FILLER}</p>"))
        self._send(404, page("Not found", "<h1>Not found</h1>"))

    do_HEAD = do_GET


def start(port: int = 0) -> ThreadingHTTPServer:
    """Start the site on a background thread. `server.server_address[1]` is the port; `server.shutdown()` stops it."""
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"The demo site is at http://127.0.0.1:{port}  (Ctrl+C stops it)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
