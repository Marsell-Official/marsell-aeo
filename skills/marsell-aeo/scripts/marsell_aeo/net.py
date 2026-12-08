"""HTTP fetching with the standard library: one request, or many at once."""

from __future__ import annotations

import gzip
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional, Sequence, TypeVar

# What a person's browser sends. Pages are read with it so the audit sees what a visitor sees;
# the AI crawlers' own user agents are sent separately, by the probes in bots.py.
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

# An HTML page is read up to this many bytes. Larger pages are reported as cut short, never silently.
PAGE_BYTES = 3 * 1024 * 1024
# The sitemap protocol's own limit for one file, uncompressed (sitemaps.org).
SITEMAP_BYTES = 50 * 1024 * 1024

T = TypeVar("T")
R = TypeVar("R")


@dataclass
class Fetched:
    url: str
    final_url: str = ""
    status: int = 0
    headers: dict = field(default_factory=dict)
    body: str = ""
    truncated: bool = False
    seconds: float = 0.0
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.status == 200

    @property
    def content_type(self) -> str:
        return self.headers.get("content-type", "").split(";")[0].strip().lower()

    def looks_like_html(self) -> bool:
        """A site that answers every path with its app's HTML serves no real robots.txt, sitemap or llms.txt."""
        if self.content_type in ("text/html", "application/xhtml+xml"):
            return True
        head = self.body[:300].lstrip().lower()
        return head.startswith("<!doctype html") or head.startswith("<html")


def _ssl_context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    try:  # Some Python installs ship without root certificates; certifi fills in when it happens to be there.
        import certifi  # type: ignore

        context.load_verify_locations(certifi.where())
    except Exception:
        pass
    return context


_CONTEXT: Optional[ssl.SSLContext] = None


def _context() -> ssl.SSLContext:
    global _CONTEXT
    if _CONTEXT is None:
        _CONTEXT = _ssl_context()
    return _CONTEXT


def _headers(message) -> dict:
    """Header names in lower case. A header sent more than once keeps every value, one per line."""
    headers: dict = {}
    for name, value in (message.items() if message else []):
        key = name.lower()
        headers[key] = f"{headers[key]}\n{value}" if key in headers else value
    return headers


def _decode(raw: bytes, headers: dict) -> str:
    encoding = headers.get("content-encoding", "").lower()
    try:
        if "gzip" in encoding or raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        elif "deflate" in encoding:
            try:
                raw = zlib.decompress(raw)
            except zlib.error:
                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
    except (OSError, EOFError, zlib.error):
        pass  # A cut-short or mislabelled body is read as it came.
    charset = "utf-8"
    content_type = headers.get("content-type", "")
    if "charset=" in content_type.lower():
        charset = content_type.lower().split("charset=", 1)[1].split(";")[0].strip().strip("\"'") or "utf-8"
    try:
        return raw.decode(charset, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def fetch(
    url: str,
    user_agent: str = BROWSER_UA,
    timeout: float = 15.0,
    max_bytes: int = PAGE_BYTES,
    accept: str = "text/html,application/xhtml+xml,application/xml;q=0.9,text/plain;q=0.8,*/*;q=0.5",
) -> Fetched:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": user_agent,
            "Accept": accept,
            "Accept-Encoding": "gzip",
            "Accept-Language": "en-US,en;q=0.8",
        },
    )
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=_context()) as response:
            headers = _headers(response.headers)
            raw = response.read(max_bytes + 1)
            truncated = len(raw) > max_bytes
            return Fetched(
                url=url,
                final_url=response.geturl(),
                status=response.status,
                headers=headers,
                body=_decode(raw[:max_bytes], headers),
                truncated=truncated,
                seconds=round(time.monotonic() - started, 2),
            )
    except urllib.error.HTTPError as err:
        headers = _headers(err.headers)
        body = ""
        try:
            body = _decode(err.read(256 * 1024), headers)
        except Exception:
            pass
        return Fetched(
            url=url,
            final_url=getattr(err, "url", url) or url,
            status=err.code,
            headers=headers,
            body=body,
            seconds=round(time.monotonic() - started, 2),
            error=f"HTTP {err.code}",
        )
    except ssl.SSLCertVerificationError as err:
        return Fetched(url=url, final_url=url, seconds=round(time.monotonic() - started, 2), error=f"certificate not verified: {err.reason}")
    except Exception as err:  # DNS failure, refused connection, timeout
        reason = getattr(err, "reason", None)
        return Fetched(url=url, final_url=url, seconds=round(time.monotonic() - started, 2), error=str(reason or err) or err.__class__.__name__)


class _NoFollow(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # the hop is reported, never taken
        return None


def next_hop(url: str, timeout: float = 8.0) -> Optional[str]:
    """Where a redirect link points: the Location of its 3xx answer, read without going there. None when it gives none."""
    opener = urllib.request.build_opener(_NoFollow, urllib.request.HTTPSHandler(context=_context()))
    request = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA, "Accept": "text/html,*/*;q=0.5"})
    try:
        with opener.open(request, timeout=timeout):
            return None
    except urllib.error.HTTPError as err:
        location = (err.headers.get("Location") or "").strip() if err.headers else ""
        return urllib.parse.urljoin(url, location) if 300 <= err.code < 400 and location else None
    except Exception:
        return None


def together(items: Sequence[T], work: Callable[[T], R], workers: int = 8) -> list:
    """Run `work` on every item at once (up to `workers` in flight) and return the results in order."""
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=max(1, min(workers, len(items)))) as pool:
        return list(pool.map(work, items))


def fetch_all(urls: Iterable[str], workers: int = 8, **kwargs) -> dict:
    unique = list(dict.fromkeys(urls))
    results = together(unique, lambda u: fetch(u, **kwargs), workers=workers)
    return dict(zip(unique, results))
