"""HTTP fetching with the standard library: one request, or many at once."""

from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Iterable, List, Optional, Sequence, Tuple, TypeVar, Union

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
# No compressed body is unpacked past the largest file the check reads on purpose, a sitemap at its protocol limit.
UNPACKED_BYTES = SITEMAP_BYTES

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
    packed: bytes = b""  # the body as it came off the wire, while its unpacking is left to the caller (fetch's `unpack`)

    @property
    def ok(self) -> bool:
        return self.status == 200

    def unpack(self) -> None:
        """Turn the bytes that came off the wire into `body`. A caller with many large files in flight asks fetch to
        leave this to it, so that it holds one of them unpacked at a time and the rest as they were sent."""
        if self.packed:
            self.body, cut = _decode(self.packed, self.headers)
            self.truncated = self.truncated or cut
            self.packed = b""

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
_CONTEXT_LOCK = threading.Lock()


def _context() -> ssl.SSLContext:
    """Built once. The first requests of a check leave together, and without the lock each of them loaded the certificate store."""
    global _CONTEXT
    with _CONTEXT_LOCK:
        if _CONTEXT is None:
            _CONTEXT = _ssl_context()
    return _CONTEXT


# ------------------------------------------------------------------ public addresses only

# A check opens the address it is given and the addresses that site names itself: a redirect, a Sitemap line, a sitemap
# index, a subdomain. On a person's own computer those are theirs to open. On a server that checks sites for strangers
# they are not: an address can name the server itself, or a machine on its private network. With public-only on, every
# request made here goes to a public internet address on one of the web's two ports, each hop of a redirect included,
# and the connection is made to the very address that was checked, so a name cannot give one address to the check and
# another to the connection. Proxies named in the environment are not used: the address checked would be the proxy's.
WEB_PORTS = (80, 443)
_PUBLIC_ONLY = False
# IPv6 addresses that carry an IPv4 one for a translator (RFC 6052). The address inside is the one that is reached.
_NAT64 = ipaddress.ip_network("64:ff9b::/96")


class Refused(OSError):
    """An address that public-only mode does not open."""


def public_only(on: bool = True) -> None:
    global _PUBLIC_ONLY
    _PUBLIC_ONLY = bool(on)


def is_public_only() -> bool:
    return _PUBLIC_ONLY


def is_public_address(text: str) -> bool:
    """Whether an IP address is one on the public internet. Not this computer, not a private or link-local network,
    not a carrier's shared range, not multicast, and not a range kept back for documentation or later use."""
    try:
        address: Union[ipaddress.IPv4Address, ipaddress.IPv6Address] = ipaddress.ip_address(text.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address):
        inner = address.ipv4_mapped or address.sixtofour
        if inner is None and address in _NAT64:
            inner = ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
        if inner is not None:
            address = inner  # the IPv4 address it carries is where the connection ends up
        elif address.teredo or address.is_site_local:
            return False
    if address.is_private or address.is_loopback or address.is_link_local or address.is_multicast or address.is_reserved or address.is_unspecified:
        return False
    return address.is_global


def _resolve(host: str, port: int) -> List[str]:
    """Every address a name answers with, as this computer's resolver gives them."""
    found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(info[4][0]) for info in found))


def public_addresses(host: str, port: int) -> List[str]:
    """The addresses a connection to this host may be made to, in public-only mode. Refused when the port is not one
    of the web's, and when any address the name answers with is not public: a name that answers with both is trusted
    for neither."""
    if port not in WEB_PORTS:
        raise Refused(f"refused: port {port} is not opened here, only the web's own ports 80 and 443")
    addresses = _resolve(host, port)
    if not addresses or not all(is_public_address(address) for address in addresses):
        raise Refused(f"refused: {host} is not an address on the public internet")
    return addresses


def refusal(target: str) -> Optional[str]:
    """Why public-only mode will not check this site, in words for the person who asked. None when it will. A name
    that does not resolve is not refused here: the check itself reports a site it could not reach."""
    try:
        parsed = urllib.parse.urlsplit(target.strip() if "://" in target else f"https://{target.strip()}")
        scheme, host, port = parsed.scheme.lower(), parsed.hostname or "", parsed.port
    except ValueError:
        return f"{target.strip()} is not a web address."
    if scheme not in ("http", "https") or not host:
        return f"{target.strip()} is not a web address."
    if parsed.username is not None or parsed.password is not None:
        return "An address with a user name or a password in it is not checked here."
    try:
        public_addresses(host, port or (80 if scheme == "http" else 443))
    except Refused as err:
        return f"{host} is not checked here: {str(err).split(': ', 1)[-1]}."
    except OSError:
        return None
    return None


def _connect(address: str, port: int, timeout, source_address=None) -> socket.socket:
    return socket.create_connection((address, port), timeout, source_address)


def _public_connection(host: str, port: int, timeout, source_address=None) -> socket.socket:
    """A connection to one of the host's checked addresses, by that address and never by the name again."""
    last: Optional[OSError] = None
    for address in public_addresses(host, port):
        try:
            sock = _connect(address, port, timeout, source_address)
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            return sock
        except OSError as err:
            last = err
    raise last or OSError(f"no address of {host} answered")


# connect() is each class's public way in, so the check holds whatever the library does around it.
class _PublicHTTPConnection(http.client.HTTPConnection):
    def connect(self) -> None:
        self.sock = _public_connection(self.host, self.port, self.timeout, getattr(self, "source_address", None))


class _PublicHTTPSConnection(http.client.HTTPSConnection):
    def connect(self) -> None:
        sock = _public_connection(self.host, self.port, self.timeout, getattr(self, "source_address", None))
        self.sock = _context().wrap_socket(sock, server_hostname=self.host)


class _PublicHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_PublicHTTPConnection, req)


class _PublicHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_PublicHTTPSConnection, req)


class _NoFollow(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # the hop is reported, never taken
        return None


def _public_opener(follow: bool) -> urllib.request.OpenerDirector:
    """An opener with the web's two protocols and nothing else: no file, no FTP, no data address, no proxy. A redirect
    is a new request through the same two handlers, so its address is checked like the first."""
    opener = urllib.request.OpenerDirector()
    for handler in (
        urllib.request.UnknownHandler(),
        _PublicHTTPHandler(),
        _PublicHTTPSHandler(),
        urllib.request.HTTPDefaultErrorHandler(),
        urllib.request.HTTPRedirectHandler() if follow else _NoFollow(),
        urllib.request.HTTPErrorProcessor(),
    ):
        opener.add_handler(handler)
    return opener


def _open(request: urllib.request.Request, timeout: float, follow: bool = True):
    """Every request of a site's check leaves through here."""
    if _PUBLIC_ONLY:
        return _public_opener(follow).open(request, timeout=timeout)
    if follow:
        return urllib.request.urlopen(request, timeout=timeout, context=_context())
    return urllib.request.build_opener(_NoFollow, urllib.request.HTTPSHandler(context=_context())).open(request, timeout=timeout)


def _headers(message) -> dict:
    """Header names in lower case. A header sent more than once keeps every value, one per line."""
    headers: dict = {}
    for name, value in (message.items() if message else []):
        key = name.lower()
        headers[key] = f"{headers[key]}\n{value}" if key in headers else value
    return headers


def _unpack(raw: bytes, wbits: int, limit: int) -> Tuple[bytearray, bool]:
    """Decompressed bytes, at most `limit` of them, and whether more were left. A few kilobytes on the wire can
    unpack to gigabytes, so the output is bounded while it is produced, never after."""
    out = bytearray()
    while raw and len(out) <= limit:
        unpacker = zlib.decompressobj(wbits)
        try:
            out += unpacker.decompress(raw, limit + 1 - len(out))
        except zlib.error:
            if not out:
                raise
            break  # bytes after the last member that are not another one
        if not unpacker.eof:
            break  # the limit was reached, or the body was cut short on the wire: what was unpacked is kept
        raw = unpacker.unused_data  # a gzip body may be several members, one after another
    cut = len(out) > limit
    del out[limit:]
    return out, cut


def _decode(raw: bytes, headers: dict, limit: int = UNPACKED_BYTES) -> Tuple[str, bool]:
    """The body as text, and whether unpacking stopped at the limit."""
    encoding = headers.get("content-encoding", "").lower()
    unpacked: Union[bytes, bytearray] = raw
    cut = False
    try:
        if "gzip" in encoding or raw[:2] == b"\x1f\x8b":
            unpacked, cut = _unpack(raw, 16 + zlib.MAX_WBITS, limit)
        elif "deflate" in encoding:
            try:
                unpacked, cut = _unpack(raw, zlib.MAX_WBITS, limit)
            except zlib.error:
                unpacked, cut = _unpack(raw, -zlib.MAX_WBITS, limit)
    except zlib.error:
        pass  # A mislabelled body is read as it came.
    return _text(unpacked, headers), cut


def _text(raw: Union[bytes, bytearray], headers: dict) -> str:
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
    unpack: bool = True,
) -> Fetched:
    """One request. With `unpack` off, a 200's body stays in `packed` as it was sent, until the caller calls unpack()."""
    # Addresses also come from the site being checked (a Sitemap line, a sitemap index, a link), so one that is not a
    # web address is answered here and never opened: no file on this computer, no other protocol.
    try:
        web = urllib.parse.urlsplit(url).scheme.lower() in ("http", "https")
    except ValueError:
        web = False
    if not web:
        return Fetched(url=url, final_url=url, error="not a web address")
    started = time.monotonic()
    try:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": user_agent,
                "Accept": accept,
                "Accept-Encoding": "gzip",
                "Accept-Language": "en-US,en;q=0.8",
            },
        )
        with _open(request, timeout) as response:
            headers = _headers(response.headers)
            raw = response.read(max_bytes + 1)
            got = Fetched(
                url=url,
                final_url=response.geturl(),
                status=response.status,
                headers=headers,
                truncated=len(raw) > max_bytes,
                packed=raw[:max_bytes],
            )
            if unpack:
                got.unpack()
            got.seconds = round(time.monotonic() - started, 2)
            return got
    except urllib.error.HTTPError as err:
        headers = _headers(err.headers)
        body = ""
        try:
            body = _decode(err.read(256 * 1024), headers)[0]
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


def next_hop(url: str, timeout: float = 8.0) -> Optional[str]:
    """Where a redirect link points: the Location of its 3xx answer, read without going there. None when it gives none."""
    request = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA, "Accept": "text/html,*/*;q=0.5"})
    try:
        with _open(request, timeout, follow=False):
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
