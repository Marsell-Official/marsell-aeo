"""The site check: can AI answer engines reach this site, read its pages, and tell who it belongs to?

Every check ends as pass, fail (with a severity), info or unknown, and says what was measured, why it
matters, and how to fix it. Where an engine's maker has written the rule down, `source` links to it.
"""

from __future__ import annotations

import json
import re
import threading
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple

from . import __version__, bots as botlist, net, page as pages, robots as robotstxt

SEVERITIES = ("critical", "high", "medium", "low")

GOOGLE_AI_GUIDE = "https://developers.google.com/search/docs/fundamentals/ai-optimization-guide"
GOOGLE_SITEMAPS = "https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap"
GOOGLE_ROBOTS_META = "https://developers.google.com/search/docs/crawling-indexing/robots-meta-tag"
# "The sitemap URL must be a fully-qualified URL; Google doesn't assume or check http/https/www.non-www alternates."
GOOGLE_ROBOTS_TXT = "https://developers.google.com/crawling/docs/robots-txt/create-robots-txt"
RFC_9309 = "https://www.rfc-editor.org/rfc/rfc9309"
LLMS_TXT = "https://llmstxt.org"

# Which page of a site is which, by the words in its address. This reads the shape of a URL, never its meaning.
PAGE_KINDS: Tuple[Tuple[str, str], ...] = (
    ("pricing", r"pricing|plans?|prices?|rates|fees|membership|tarifs?|preise|precios|prijzen"),
    ("about", r"about|about-us|company|our-story|team|who-we-are"),
    ("docs", r"docs?|documentation|developers?|api|guides?|help|support|kb|knowledge-base"),
    ("blog", r"blog|news|articles?|journal|insights|resources|stories"),
    ("compare", r"compare|comparisons?|vs|alternatives?"),
    ("faq", r"faqs?|questions"),
    ("products", r"products?|shop|store|collections?|services?|menu|features|solutions"),
    ("contact", r"contact|contact-us|locations?|find-us|visit"),
)

# A firewall's "prove you are human" page, by the words it carries.
CHALLENGE_MARKERS = (
    "just a moment...",
    "attention required! | cloudflare",
    "cf-browser-verification",
    "enable javascript and cookies to continue",
    "verify you are human",
    "px-captcha",
    "access denied",
    "request unsuccessful. incapsula",
)

# Where a business's official profiles live. Used to prefill a sameAs list from the homepage's own links.
PROFILE_HOSTS = (
    "linkedin.com", "x.com", "twitter.com", "instagram.com", "facebook.com", "youtube.com", "tiktok.com",
    "github.com", "threads.net", "threads.com", "pinterest.com", "crunchbase.com", "wikipedia.org",
    "wikidata.org", "bsky.app", "producthunt.com", "g2.com", "trustpilot.com", "yelp.com",
)

ENTITY_TYPES = (
    "Organization", "Corporation", "LocalBusiness", "OnlineBusiness", "OnlineStore", "NGO", "EducationalOrganization",
    "Person", "SoftwareApplication", "WebApplication", "MobileApplication", "ProfessionalService", "LegalService",
    "Attorney", "MedicalBusiness", "MedicalOrganization", "Physician", "Dentist", "Restaurant", "Store",
    "AccountingService", "FinancialService", "HomeAndConstructionBusiness", "HealthAndBeautyBusiness",
    "SportsActivityLocation", "FoodEstablishment", "LodgingBusiness", "AutomotiveBusiness", "RealEstateAgent",
    "Brand", "NewsMediaOrganization", "MusicGroup",
)

ARCHETYPES = ("saas", "dtc", "local", "law", "creator", "individual", "creative", "enterprise")


def _check(
    id: str,
    group: str,
    title: str,
    status: str,
    severity: Optional[str] = None,
    summary: str = "",
    why: str = "",
    fix: str = "",
    snippet: str = "",
    source: str = "",
    evidence: Optional[dict] = None,
) -> dict:
    return {
        "id": id,
        "group": group,
        "title": title,
        "status": status,  # pass | fail | info | unknown
        "severity": severity if status == "fail" else None,
        "summary": summary,
        "why": why,
        "fix": fix if status in ("fail", "info", "unknown") else "",
        "snippet": snippet if status in ("fail", "info") else "",
        "source": source,
        "evidence": evidence or {},
    }


GROUPS = (
    ("access", "Can AI engines get in?"),
    ("read", "Can they read the pages?"),
    ("identity", "Do the pages say who you are?"),
    ("discovery", "Can they find every page, and tell what is new?"),
)


# --------------------------------------------------------------------------- helpers


def _bare(host: str) -> str:
    host = host.lower()
    return host[4:] if host.startswith("www.") else host


def _same_site(host: str, home_host: str) -> bool:
    return _bare(host) == _bare(home_host)


def _plural(n: int, one: str, many: Optional[str] = None) -> str:
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


def _join(items: List[str]) -> str:
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _classify(path: str) -> Optional[Tuple[str, int]]:
    """(kind, depth) when a segment of the path names a kind of page."""
    segments = [s for s in path.lower().split("/") if s]
    for depth, segment in enumerate(segments, start=1):
        segment = re.sub(r"\.(html?|php|aspx?)$", "", segment)
        for kind, pattern in PAGE_KINDS:
            if re.fullmatch(pattern, segment):
                return kind, depth
    return None


def find_key_pages(home_url: str, links: List[str]) -> Dict[str, str]:
    """One page per kind (pricing, about, docs, ...), the shallowest and shortest address that names it."""
    home = urllib.parse.urlparse(home_url)
    best: Dict[str, Tuple[int, int, str]] = {}
    for link in links:
        try:
            url = urllib.parse.urlparse(urllib.parse.urljoin(home_url, link))
        except ValueError:
            continue
        if url.scheme not in ("http", "https") or not url.hostname or not _same_site(url.hostname, home.hostname or ""):
            continue
        found = _classify(url.path)
        if not found:
            continue
        kind, depth = found
        segments = len([s for s in url.path.split("/") if s])
        if segments != depth:
            continue  # the page of that name itself, not something filed under it
        clean = urllib.parse.urlunparse((url.scheme, url.netloc, url.path, "", "", ""))
        rank = (depth, len(url.path), clean)
        if kind not in best or rank < best[kind]:
            best[kind] = rank
    return {kind: rank[2] for kind, rank in best.items()}


# --------------------------------------------------------------------------- sitemaps


_BOM = chr(0xFEFF)  # the byte-order mark some programs write first in a file
_FIRST_MARK = re.compile(r"[^\s" + _BOM + "]")  # the first character that is neither space nor that mark
_XML_FEED = 1024 * 1024  # characters handed to the XML parser at a time


def _declares_entities(text: str) -> bool:
    """A DOCTYPE in the file's head, or an ENTITY anywhere. Looked for in place: a sitemap can be 50 MB, and a
    second copy of it in capitals was a real share of the memory a large site cost."""
    at = text.find("<!")
    while at != -1:
        word = text[at + 2:at + 9].upper()
        if word.startswith("ENTITY") or (word == "DOCTYPE" and at < 4096):
            return True
        at = text.find("<!", at + 2)
    return False


def _xml_events(text: str, begin: int) -> Iterator[Tuple[str, Any]]:
    """The parser's start and end events for the file, fed a piece at a time."""
    parser: Any = ET.XMLPullParser(events=("start", "end"))  # asked for these two events only, so each is (name, element)
    for at in range(begin, len(text), _XML_FEED):
        parser.feed(text[at:at + _XML_FEED])
        yield from parser.read_events()
    parser.close()
    yield from parser.read_events()


def parse_sitemap(text: str) -> Tuple[str, List[str], List[Optional[str]], List[str]]:
    """(kind, page addresses, their lastmod dates, child sitemaps). kind: urlset | index | text | invalid."""
    # A sitemap needs no DTD. One that declares a DOCTYPE or an ENTITY is not parsed at all, which closes the
    # door on entity-expansion and external-entity tricks from a site being audited.
    if _declares_entities(text):
        return "invalid", [], [], []
    first = _FIRST_MARK.search(text)
    if not first or text[first.start()] != "<":
        lines = [line.strip() for line in text.lstrip(_BOM).splitlines() if line.strip()]
        if lines and all(line.startswith(("http://", "https://")) for line in lines):
            return "text", lines, [None] * len(lines), []
        return "invalid", [], [], []
    name = ""
    root = None
    depth = 0
    locs: List[str] = []
    lastmods: List[Optional[str]] = []
    children: List[str] = []
    try:
        for event, element in _xml_events(text, first.start()):
            if event == "start":
                depth += 1
                if depth == 1:
                    root, name = element, element.tag.rsplit("}", 1)[-1].lower()
                continue
            if depth == 2 and root is not None:
                tag = element.tag.rsplit("}", 1)[-1].lower()
                loc, lastmod = None, None
                for child in element:
                    child_tag = child.tag.rsplit("}", 1)[-1].lower()
                    if child_tag == "loc" and child.text:
                        loc = child.text.strip()
                    elif child_tag == "lastmod" and child.text:
                        lastmod = child.text.strip()[:10]
                if tag == "sitemap" and loc:
                    children.append(loc)
                elif tag == "url" and loc:
                    locs.append(loc)
                    lastmods.append(lastmod)
                root.clear()  # the entry is read, so it is let go: the whole tree of a large sitemap is never held
            depth -= 1
    except ET.ParseError:
        return "invalid", [], [], []
    if name == "sitemapindex":
        return "index", locs, lastmods, children
    if name == "urlset":
        return "urlset", locs, lastmods, children
    return "invalid", [], [], []


def named_sitemaps(robots: robotstxt.Robots, robots_url: str) -> Tuple[List[str], List[str]]:
    """(the sitemap addresses robots.txt names, the lines among them that are not full addresses).

    Google reads a Sitemap line only as a full address. One written as a path is still read here, from the robots
    file's own host, so the check sees the site's pages, and the lines are handed back so the check can say so."""
    addresses: List[str] = []
    partial: List[str] = []
    for line in robots.sitemaps:
        try:
            full = bool(urllib.parse.urlsplit(line).scheme)
            address = urllib.parse.urljoin(robots_url, line)
        except ValueError:
            continue  # not an address at all
        if not full:
            partial.append(line)
        if address not in addresses:
            addresses.append(address)
    return addresses, partial


def _read_sitemap(url: str, timeout: float, turn: threading.Lock) -> dict:
    """One sitemap file: what it is, the pages it lists, their dates and the sitemap files it names.

    A sitemap file may be 50 MB of text once unpacked, and a large site names many. A check downloads them together,
    as they were sent (a few megabytes each), and takes `turn` to unpack and read each, so it holds one file's text
    at a time and never all of them."""
    got = net.fetch(url, timeout=timeout, max_bytes=net.SITEMAP_BYTES, accept="application/xml,text/xml,text/plain,*/*;q=0.5", unpack=False)
    entry = {"url": url, "status": got.status, "kind": "missing", "urls": 0}
    locs: List[str] = []
    lastmods: List[Optional[str]] = []
    children: List[str] = []
    with turn:
        got.unpack()
        if got.status == 200 and not got.looks_like_html():
            entry["kind"], locs, lastmods, children = parse_sitemap(got.body)
            entry["urls"] = len(locs)
        elif got.status == 200:
            entry["kind"] = "html"
        elif got.error and got.status == 0:
            entry["kind"] = "unreachable"
            entry["error"] = got.error
        got.body = ""
    return {"entry": entry, "locs": locs, "lastmods": lastmods, "children": children}


def read_sitemaps(start: List[str], timeout: float, max_files: int) -> dict:
    files: List[dict] = []
    locs: List[str] = []
    lastmods: List[Optional[str]] = []
    queue = list(dict.fromkeys(start))
    seen = set(queue)
    waiting = 0
    turn = threading.Lock()  # this check's own: two checks in one process do not wait on each other
    while queue and len(files) < max_files:
        batch, queue = queue[: max_files - len(files)], queue[max_files - len(files):]
        for read in net.together(batch, lambda url: _read_sitemap(url, timeout, turn)):
            files.append(read["entry"])
            locs += read["locs"]
            lastmods += read["lastmods"]
            for child in read["children"]:
                if child not in seen:
                    seen.add(child)
                    queue.append(child)
        waiting = len(queue)
    return {"files": files, "locs": locs, "lastmods": lastmods, "notRead": waiting}


def lastmod_pattern(lastmods: List[Optional[str]]) -> dict:
    dated = [d for d in lastmods if d]
    result = {"urls": len(lastmods), "dated": len(dated), "topDate": None, "topCount": 0, "sameDay": False}
    if not dated:
        return result
    top_date, top_count = Counter(dated).most_common(1)[0]
    result.update(topDate=top_date, topCount=top_count)
    # "One date on most pages": more than half of at least ten dated pages. A five-page site launched in a day is not the case.
    result["sameDay"] = len(dated) >= 10 and top_count * 2 > len(dated)
    return result


# --------------------------------------------------------------------------- the audit


def audit_site(
    target: str,
    extra_pages: Optional[List[str]] = None,
    archetype: Optional[str] = None,
    timeout: float = 15.0,
    max_sitemaps: int = 10,
    probe: bool = True,
) -> dict:
    target = target.strip()
    parsed = urllib.parse.urlparse(target if "://" in target else f"https://{target}")
    origin = f"{parsed.scheme}://{parsed.netloc}"
    home_url = origin + (parsed.path or "/")
    host = parsed.hostname or ""

    # 1. The homepage as a browser gets it, and the three well-known files, at once.
    first = net.fetch_all([home_url, f"{origin}/robots.txt", f"{origin}/llms.txt", f"{origin}/llms-full.txt"], timeout=timeout)
    home = first[home_url]
    robots_file = first[f"{origin}/robots.txt"]
    llms = first[f"{origin}/llms.txt"]
    llms_full = first[f"{origin}/llms-full.txt"]

    if home.final_url:  # follow the site to where it really lives (example.com -> www.example.com)
        landed = urllib.parse.urlparse(home.final_url)
        if landed.hostname and landed.hostname != host and _same_site(landed.hostname, host):
            host = landed.hostname
    # A site that does not answer this check may answer everyone else: a firewall that turns away a server's address
    # refuses the homepage and every file beside it. So when the homepage did not answer, a file that was refused is
    # reported as not read, never as missing, and nothing is said about what could not be looked at.
    answered = home.status == 200
    home_page = pages.read(home.body) if answered else pages.Page()
    home_path = urllib.parse.urlparse(home.final_url or home_url).path or "/"

    robots_real = robots_file.status == 200 and not robots_file.looks_like_html()
    robots = robotstxt.parse(robots_file.body) if robots_real else robotstxt.Robots()

    # 2. Sitemaps: the ones robots.txt names, else the usual address. A site that lives in a folder of its host
    # (a project page such as name.github.io/project/) cannot publish at the host's root, so its own folder is tried too.
    robots_sitemaps, partial_sitemap_lines = named_sitemaps(robots, robots_file.final_url or f"{origin}/robots.txt")
    sitemap_start = robots_sitemaps or [f"{origin}/sitemap.xml"]
    sitemaps = read_sitemaps(sitemap_start, timeout=timeout, max_files=max_sitemaps)
    if not robots.sitemaps and not sitemaps["locs"]:
        folder = home_path if home_path.endswith("/") else home_path.rsplit("/", 1)[0] + "/"
        guesses = [f"{origin}/sitemap_index.xml", f"{origin}/wp-sitemap.xml"]
        if folder != "/":
            guesses.insert(0, f"{origin}{folder}sitemap.xml")
        for guess in guesses:
            tried = read_sitemaps([guess], timeout=timeout, max_files=max_sitemaps)
            if tried["locs"]:
                sitemaps = tried
                break

    # 3. The pages a buyer reads: found by their addresses in the homepage's links and the sitemap.
    links = [href for href, _ in home_page.anchors] + sitemaps["locs"]
    key_pages = find_key_pages(home.final_url or home_url, links)
    for extra in extra_pages or []:
        key_pages[f"page:{extra}"] = urllib.parse.urljoin(origin + "/", extra)
    fetched_pages = net.fetch_all(key_pages.values(), timeout=timeout)

    page_rows: List[dict] = []
    read_pages: Dict[str, pages.Page] = {}

    def add_page(kind: str, url: str, got: net.Fetched, parsed_page: pages.Page) -> None:
        nodes, errors = parsed_page.jsonld()
        header = got.headers.get("x-robots-tag", "")
        read_pages[kind] = parsed_page
        page_rows.append({
            "kind": kind.split(":", 1)[0],
            "url": got.final_url or url,
            "path": urllib.parse.urlparse(got.final_url or url).path or "/",
            "status": got.status,
            "error": got.error,
            "seconds": got.seconds,
            "words": parsed_page.words,
            "scriptShell": pages.is_script_shell(parsed_page) if got.status == 200 else False,
            "title": parsed_page.title,
            "description": parsed_page.meta.get("description", ""),
            "canonical": parsed_page.canonical,
            "noindex": parsed_page.noindex(header) if got.status == 200 else False,
            "nosnippet": parsed_page.nosnippet(header) if got.status == 200 else False,
            "schemaTypes": sorted({t for node in nodes for t in pages.types_of(node)}),
            "schemaErrors": errors,
            "h1": parsed_page.headings["h1"][:3],
            "hasPrice": parsed_page.has_price() if got.status == 200 else False,
            "truncated": got.truncated,
        })

    add_page("home", home_url, home, home_page)
    for kind, url in key_pages.items():
        got = fetched_pages[url]
        add_page(kind, url, got, pages.read(got.body) if got.status == 200 else pages.Page())

    # 4. robots.txt, crawler by crawler, on the homepage and on each section a buyer reads.
    sections: List[Tuple[str, List[str]]] = [(home_path, [home_path])]
    for row in page_rows[1:]:
        if row["status"] != 200:
            continue
        path = row["path"]
        tests = [path]
        if not path.endswith("/"):
            tests.append(path + "/")
        prefix = path.rstrip("/") + "/"
        deeper = next((urllib.parse.urlparse(loc).path for loc in sitemaps["locs"] if urllib.parse.urlparse(loc).path.startswith(prefix) and urllib.parse.urlparse(loc).path != prefix), None)
        if deeper:
            tests.append(deeper)
        if path not in [s[0] for s in sections]:
            sections.append((path, tests))

    # Known: the file was read (a web page in its place holds no rules), or it is absent, which allows everything.
    # Absent is any 4xx but 429 (RFC 9309, section 2.3.1.3). When the homepage did not answer either, only a plain
    # "not here" (404, 410) is taken as absent: a 403 there is the refusal this whole check met, not the file's answer.
    robots_absent = 400 <= robots_file.status < 500 and robots_file.status != 429 and (answered or robots_file.status in (404, 410))
    robots_known = robots_file.status == 200 or robots_absent
    bot_rows: List[dict] = []
    for bot in botlist.BOTS:
        row = {
            "token": bot.token, "maker": bot.maker, "role": bot.role, "powers": bot.powers, "docs": bot.docs, "note": bot.note,
            "addressed": robotstxt.addressed(robots, bot.token), "paths": {}, "blocked": [], "probe": None,
        }
        for label, tests in sections:
            verdict = None
            blocked_path = label
            for path in tests:
                v = robotstxt.evaluate(robots, bot.token, path, fallback=bot.fallback)
                if verdict is None or (verdict.allowed and not v.allowed):
                    verdict = v
                    blocked_path = path
            assert verdict is not None
            row["paths"][label] = {"allowed": verdict.allowed, "via": verdict.via, "rule": verdict.rule, "group": verdict.group}
            if not verdict.allowed:
                row["blocked"].append({"path": blocked_path, "via": verdict.via, "rule": verdict.rule, "group": verdict.group})
        bot_rows.append(row)

    # 5. Subdomains that hold content: the ones the site links to, and the three usual names.
    bare = _bare(host)
    sub_hosts: List[str] = []
    for link in links:
        try:
            link_host = (urllib.parse.urlparse(urllib.parse.urljoin(home_url, link)).hostname or "").lower()
        except ValueError:
            continue
        if link_host and link_host.endswith("." + bare) and not _same_site(link_host, host) and link_host not in sub_hosts:
            sub_hosts.append(link_host)
    linked_subs = list(sub_hosts)
    for name in ("docs", "blog", "help"):
        guess = f"{name}.{bare}"
        if guess not in sub_hosts and "." in bare and not bare.replace(".", "").isdigit():  # an IP address has no subdomains
            sub_hosts.append(guess)
    sub_fetched = net.fetch_all([f"https://{h}/robots.txt" for h in sub_hosts], timeout=min(timeout, 8.0))
    subdomains: List[dict] = []
    for sub_host in sub_hosts:
        got = sub_fetched[f"https://{sub_host}/robots.txt"]
        if got.status == 0 and sub_host not in linked_subs:
            continue  # a guessed name that does not exist
        entry = {"host": sub_host, "status": got.status, "blocked": []}
        if got.status == 200 and not got.looks_like_html():
            sub_robots = robotstxt.parse(got.body)
            for bot in botlist.BOTS:
                if not botlist.reaches_answers(bot):
                    continue
                v = robotstxt.evaluate(sub_robots, bot.token, "/", fallback=bot.fallback)
                if not v.allowed:
                    entry["blocked"].append({"token": bot.token, "role": bot.role, "via": v.via, "rule": v.rule})
        subdomains.append(entry)

    # 6. The same homepage, asked for the way each AI crawler asks.
    probes: List[dict] = []
    if probe and home.status == 200:
        base_head = home.body[:8000].lower()

        def ask(bot: botlist.Bot) -> dict:
            got = net.fetch(home.final_url or home_url, user_agent=bot.ua or "", timeout=timeout)
            words = pages.read(got.body).words if got.status == 200 else 0
            head = got.body[:8000].lower()
            if got.status == 0:
                result = "error"
            elif got.headers.get("cf-mitigated") or any(m in head and m not in base_head for m in CHALLENGE_MARKERS):
                result = "challenged"  # a "checking your browser" page, whatever status it came with
            elif got.status != 200:
                result = "blocked"
            else:
                result = "ok"
            return {"token": bot.token, "role": bot.role, "status": got.status, "result": result, "words": words, "error": got.error}

        probes = net.together(list(botlist.PROBE_BOTS), ask, workers=2)
        by_token = {p["token"]: p for p in probes}
        for row in bot_rows:
            row["probe"] = by_token.get(row["token"])

    # ----------------------------------------------------------------------- checks
    checks: List[dict] = []
    section_labels = [s[0] for s in sections]

    # -- access: is the site up
    if answered:
        checks.append(_check("site_reachable", "access", "The site answers", "pass", summary=f"{home.final_url or home_url} answered 200 in {home.seconds} s."))
    else:
        said = home.error or f"HTTP {home.status}"
        checks.append(_check(
            "site_reachable", "access", "The site does not answer", "fail", "critical",
            summary=f"{home_url} answered: {said}.",
            why="A page that does not load for a browser does not load for a crawler either, and nothing on it can be checked until it does.",
            fix="Open the address in a browser from another network. If it loads there, a firewall is refusing the computer that ran this check; run the check again from elsewhere.",
        ))

    # -- access: robots.txt itself
    if robots_real:
        groups = len(robots.groups)
        checks.append(_check("robots_txt", "access", "robots.txt is readable", "pass", summary=f"{origin}/robots.txt holds {_plural(groups, 'group')} of rules and names {_plural(len(robots.sitemaps), 'sitemap')}.", source=RFC_9309))
    elif robots_file.status == 200:
        checks.append(_check(
            "robots_txt", "access", "robots.txt returns a web page, not rules", "fail", "low",
            summary=f"{origin}/robots.txt answers 200 with HTML. The site sends its app for every address, this one included.",
            why="Crawlers find no rules in it, so all of them are allowed. That is likely what you want, but nothing in the file says so, and a Sitemap line has nowhere to live.",
            fix="Serve a real text file at /robots.txt.",
            snippet=f"User-agent: *\nAllow: /\n\nSitemap: {origin}/sitemap.xml",
            source=RFC_9309,
        ))
    elif robots_absent:
        checks.append(_check("robots_txt", "access", "No robots.txt, so every crawler is allowed", "pass", summary=f"{origin}/robots.txt answered {robots_file.status}. A missing file means no restrictions.", source=RFC_9309))
    elif answered and (robots_file.status >= 500 or robots_file.status == 429):
        checks.append(_check(
            "robots_txt", "access", "robots.txt answers with an error", "fail", "critical",
            summary=f"{origin}/robots.txt answered {robots_file.status}.",
            why="When robots.txt cannot be reached, a crawler must assume the whole site is off limits until it can read the file again (RFC 9309, section 2.3.1.4).",
            fix="Make /robots.txt answer 200 with your rules, or 404 if you have none. A server error is the one answer that closes the site.",
            source=RFC_9309,
        ))
    elif not answered and robots_file.status:
        checks.append(_check(
            "robots_txt", "access", "robots.txt could not be read", "unknown",
            summary=f"{origin}/robots.txt answered {robots_file.status}, and the homepage did not answer either. That is this check being turned away, and it says nothing about the file.",
            fix="Run the check from a network the site answers. Which crawlers are allowed is not known until the file is read.",
        ))
    else:
        checks.append(_check(
            "robots_txt", "access", "robots.txt could not be read", "unknown",
            summary=f"{origin}/robots.txt: {robots_file.error or robots_file.status}.",
            fix="Run the check again. Which crawlers are allowed is not known until the file is read.",
        ))

    # -- access: search and live crawlers
    def blocked_of(role: str) -> List[dict]:
        return [row for row in bot_rows if row["role"] == role and row["blocked"]]

    def allow_lines(rows: List[dict]) -> str:
        return "\n\n".join(f"User-agent: {row['token']}\nAllow: /" for row in rows)

    def describe(rows: List[dict]) -> str:
        parts = []
        for row in rows:
            where = sorted({b["path"] for b in row["blocked"]})
            rule = row["blocked"][0]
            group = "its own group" if rule["via"] == "explicit" and (rule["group"] or "").lower() == row["token"].lower() else f"the {rule['group']} group"
            parts.append(f"{row['token']} ({row['powers']}) on {_join(where)}: `{rule['rule']}` in {group}")
        return "; ".join(parts) + "."

    if robots_known:
        for role, check_id, noun, explicit_severity in (("search", "ai_search_access", "search", "critical"), ("live", "ai_live_access", "live-answer", "high")):
            role_rows = [row for row in bot_rows if row["role"] == role]
            blocked = blocked_of(role)
            if not blocked:
                checks.append(_check(
                    check_id, "access", f"robots.txt lets every AI {noun} crawler in", "pass",
                    summary=f"{_join([r['token'] for r in role_rows])} may read {_join(section_labels)}.",
                ))
                continue
            explicit = [row for row in blocked if any(b["via"] == "explicit" for b in row["blocked"])]
            severity = explicit_severity if explicit else ("high" if role == "search" else "medium")
            notes = " ".join(dict.fromkeys(row["note"] for row in blocked if row["note"]))
            if role == "search":
                why = "These crawlers build the index an assistant searches before it answers. A page they may not fetch cannot be cited or recommended by that assistant. " + notes
            else:
                why = "These fetch a page at the moment a person asks about it, or ground an answer in it. " + notes
            fix = "Remove the Disallow that catches them, or add a group for each crawler above your wildcard group. A crawler with its own group ignores the * group."
            checks.append(_check(
                check_id, "access", f"robots.txt blocks {_plural(len(blocked), f'AI {noun} crawler')}", "fail", severity,
                summary=describe(blocked), why=why.strip(), fix=fix, snippet=allow_lines(blocked), source=blocked[0]["docs"] or RFC_9309,
                evidence={"blocked": [{"token": r["token"], "blocked": r["blocked"]} for r in blocked]},
            ))
        training_blocked = blocked_of("training")
        if training_blocked:
            checks.append(_check(
                "ai_training_choice", "access", f"{_plural(len(training_blocked), 'training crawler')} blocked, by your choice", "info",
                summary=f"robots.txt blocks {_join([r['token'] for r in training_blocked])}.",
                why="Training crawlers collect text for future models. Blocking them is the owner's call and hides nothing from live answers: each maker runs a separate crawler for search.",
            ))
        else:
            checks.append(_check(
                "ai_training_choice", "access", "No training crawler is blocked", "info",
                summary="GPTBot, ClaudeBot, CCBot and the other training crawlers may read the site.",
                why="That is a choice, not a fault. To keep your pages out of model training without leaving AI answers, disallow the training crawlers only.",
                snippet="User-agent: GPTBot\nDisallow: /\n\nUser-agent: ClaudeBot\nDisallow: /\n\nUser-agent: CCBot\nDisallow: /",
            ))

    # -- access: subdomains
    sub_blocked = [s for s in subdomains if s["blocked"]]
    sub_read = [s for s in subdomains if s["status"] == 200]
    if sub_blocked:
        explicit = any(b["via"] == "explicit" for s in sub_blocked for b in s["blocked"])
        checks.append(_check(
            "subdomain_access", "access", f"{_plural(len(sub_blocked), 'subdomain')} {'blocks' if len(sub_blocked) == 1 else 'block'} AI crawlers", "fail", "critical" if explicit else "high",
            summary="; ".join(f"{s['host']} blocks {_join(sorted({b['token'] for b in s['blocked']}))}" for s in sub_blocked) + ".",
            why="Each subdomain has its own robots.txt. Docs, blog and help sites are often the pages assistants cite most, and they are often hosted by another service with its own defaults.",
            fix="Open each subdomain's own robots.txt (usually a setting in the docs or blog host) and allow the crawlers there.",
            evidence={"subdomains": sub_blocked}, source=ANTHROPIC_NOTE,
        ))
    elif sub_read:
        checks.append(_check("subdomain_access", "access", "Subdomains let AI crawlers in", "pass", summary=f"Read robots.txt on {_join([s['host'] for s in sub_read])}: no AI search or live-answer crawler is blocked."))

    # -- access: the firewall
    if probes:
        answer_probes = [p for p in probes if p["role"] in ("search", "live")]
        stopped = [p for p in answer_probes if p["result"] in ("blocked", "challenged")]
        training_stopped = [p for p in probes if p["role"] == "training" and p["result"] in ("blocked", "challenged")]
        if stopped:
            checks.append(_check(
                "firewall", "access", f"Requests in the name of {_plural(len(stopped), 'AI crawler')} were turned away", "fail", "medium",
                summary="A browser got the homepage. The same request naming " + _join([f"{p['token']} (answered {p['status']}{', a challenge page' if p['result'] == 'challenged' else ''})" for p in stopped]) + " did not. These requests came from the computer that ran this check, not from the crawler's own network, so confirm in the firewall's bot log before changing anything.",
                why="robots.txt can say yes while the firewall says no, and the crawler only meets the firewall. A firewall that checks crawler IP addresses may turn away a request that only carries the crawler's name and still let the real crawler in.",
                fix="In your CDN or firewall, allow each AI crawler by its user agent together with its maker's published IP ranges. On Cloudflare, check the AI bot settings under Security, and note that Bot Fight Mode cannot be skipped by a custom rule.",
                source=botlist.PERPLEXITY_DOCS, evidence={"probes": probes},
            ))
        else:
            extra = f" {_join([p['token'] for p in training_stopped])} (training) {'was' if len(training_stopped) == 1 else 'were'} turned away, which is a choice." if training_stopped else ""
            checks.append(_check(
                "firewall", "access", "The firewall lets AI crawlers through", "pass",
                summary=f"Asked for the homepage as {_join([p['token'] for p in answer_probes])}: each got the page.{extra}",
                evidence={"probes": probes},
            ))

    # -- read: noindex and nosnippet
    live_rows = [row for row in page_rows if row["status"] == 200]
    noindexed = [row for row in live_rows if row["noindex"]]
    if noindexed:
        checks.append(_check(
            "indexable", "read", "1 page tells search engines not to index it" if len(noindexed) == 1 else f"{len(noindexed)} pages tell search engines not to index them", "fail", "critical",
            summary=f"noindex on {_join([row['path'] for row in noindexed])}, in a robots meta tag or an X-Robots-Tag header.",
            why="Google: to be shown in AI Overviews or AI Mode, a page must be indexed. A noindex page is in no index, so no assistant that searches can find it.",
            fix="Remove noindex from the pages buyers should find. It is often left on from a staging setup.",
            source=GOOGLE_AI_GUIDE,
        ))
    elif live_rows:
        checks.append(_check("indexable", "read", "No page checked is marked noindex", "pass", summary=f"Checked {_join([row['path'] for row in live_rows])}.", source=GOOGLE_AI_GUIDE))

    unquotable = [row for row in live_rows if row["nosnippet"] and not row["noindex"]]
    if unquotable:
        checks.append(_check(
            "quotable", "read", "1 page forbids being quoted" if len(unquotable) == 1 else f"{len(unquotable)} pages forbid being quoted", "fail", "high",
            summary=f"nosnippet or max-snippet:0 on {_join([row['path'] for row in unquotable])}.",
            why="Google: a page must be eligible to be shown with a snippet to appear in its generative AI features. Apple uses the same tag to keep a page out of Siri's and Spotlight's AI answers.",
            fix="Remove nosnippet and max-snippet:0 from pages you want assistants to quote. To hold back one passage only, wrap it in an element with the data-nosnippet attribute.",
            source=GOOGLE_AI_GUIDE,
        ))
    elif live_rows:
        checks.append(_check("quotable", "read", "Pages may be quoted", "pass", summary="No nosnippet or max-snippet:0 on the pages checked.", source=GOOGLE_AI_GUIDE))

    # -- read: raw HTML
    shells = [row for row in live_rows if row["scriptShell"]]
    if shells:
        checks.append(_check(
            "raw_html", "read", "1 page is empty until JavaScript runs" if len(shells) == 1 else f"{len(shells)} pages are empty until JavaScript runs", "fail", "high",
            summary="; ".join(f"{row['path']} has {_plural(row['words'], 'word')} in its HTML" for row in shells) + ".",
            why="Google says it can process JavaScript. OpenAI, Anthropic and Perplexity do not say their crawlers run it, so words that exist only after scripts run may never reach them.",
            fix="Send the words in the HTML itself: server-side rendering, static generation, or pre-rendering for the pages buyers read.",
            source="https://developers.google.com/search/docs/crawling-indexing/javascript/javascript-seo-basics",
        ))
    elif live_rows:
        checks.append(_check("raw_html", "read", "Pages carry their words in the HTML", "pass", summary="; ".join(f"{row['path']}: {row['words']:,} words" for row in live_rows) + ", read without running scripts."))

    # -- read: pricing
    pricing = next((row for row in page_rows if row["kind"] == "pricing"), None)
    if pricing and pricing["status"] == 200:
        if pricing["hasPrice"]:
            checks.append(_check("pricing_readable", "read", "Prices are in the pricing page's HTML", "pass", summary=f"{pricing['path']} shows prices without running scripts."))
        else:
            checks.append(_check(
                "pricing_readable", "read", "The pricing page shows no price until scripts run", "fail", "medium",
                summary=f"{pricing['path']} answered 200 with {pricing['words']:,} words and no price among them.",
                why="An assistant asked what you cost answers from what it can read. With no price in the HTML it guesses from other sites or from habit, which is how invented prices and invented free trials get said.",
                fix="Write the prices, the billing period and whether there is a free plan or trial as plain text in the page's HTML.",
            ))
    elif answered:  # with no homepage to read, no link was looked at
        checks.append(_check(
            "pricing_readable", "read", "No pricing page found", "info",
            summary="Neither the homepage's links nor the sitemap name a pricing or plans page.",
            fix="If prices live at another address, check it by adding --page /that-address.",
        ))

    # -- identity: title and description
    if home.status == 200:
        missing = [name for name, value in (("a <title>", home_page.title), ("a meta description", home_page.meta.get("description", ""))) if not value.strip()]
        if missing:
            checks.append(_check(
                "title_description", "identity", f"The homepage is missing {_join(missing)}", "fail", "low",
                summary="Read from the homepage's HTML.",
                why="The title and description are the first words a search index stores for a page and the label an assistant shows beside a link.",
                fix="Add a title that names the business and what it is, and a one-sentence description.",
            ))
        else:
            checks.append(_check("title_description", "identity", "The homepage has a title and a description", "pass", summary=f"“{home_page.title}”"))

        # -- identity: canonical
        canonical = home_page.canonical
        if canonical:
            canon_host = urllib.parse.urlparse(urllib.parse.urljoin(home.final_url or home_url, canonical)).hostname or ""
            if canon_host and not _same_site(canon_host, host):
                checks.append(_check(
                    "canonical", "identity", "The homepage's canonical points to another site", "fail", "medium",
                    summary=f"<link rel=\"canonical\"> is {canonical}, on {canon_host}.",
                    why="A canonical tells search engines which address is the original. Pointed at another host, it hands that host the credit for this page.",
                    fix=f"Point the canonical at this site's own address: {home.final_url or home_url}",
                ))
            else:
                checks.append(_check("canonical", "identity", "The canonical points to this site", "pass", summary=canonical))

        # -- identity: structured data
        all_nodes = list(home_page.jsonld()[0])
        all_errors = [(row["path"], err) for row in page_rows for err in row["schemaErrors"]]
        for kind, parsed_page in read_pages.items():
            if kind != "home":
                all_nodes += parsed_page.jsonld()[0]
        if all_errors:
            checks.append(_check(
                "structured_data", "identity", f"{_plural(len(all_errors), 'structured data block')} do not parse", "fail", "medium",
                summary="; ".join(f"{path}: {err}" for path, err in all_errors[:5]) + ".",
                why="A JSON-LD block with a syntax error is ignored whole, so the facts in it (name, prices, hours) are read by no one.",
                fix="Paste the block into a JSON validator and fix the reported position. A trailing comma or an unescaped quote is the usual cause.",
            ))
        elif all_nodes:
            types = sorted({t for node in all_nodes for t in pages.types_of(node)})
            checks.append(_check("structured_data", "identity", "Structured data is present and valid", "pass", summary=f"JSON-LD types found: {_join(types)}."))
        else:
            checks.append(_check(
                "structured_data", "identity", "No structured data", "fail", "low",
                summary="No JSON-LD block on the pages checked.",
                why="Google says structured data is not required for its AI features. It is still the one place a page states its facts in a form no reader has to interpret, and it feeds rich results.",
                fix="Add one JSON-LD block to the homepage that says what the business is.",
                snippet=_entity_snippet(home_page, home.final_url or home_url, archetype),
                source=GOOGLE_AI_GUIDE,
            ))

        entity = next((node for node in pages.find_nodes(all_nodes, ENTITY_TYPES) if isinstance(node.get("name"), str)), None)
        if all_nodes and not all_errors:
            if entity is None:
                checks.append(_check(
                    "entity", "identity", "Structured data does not name the business", "fail", "low",
                    summary="None of the JSON-LD blocks is an Organization, LocalBusiness, Person or SoftwareApplication with a name.",
                    why="This is the block that tells a machine which business the site belongs to, in the business's own words.",
                    fix="Add this to the homepage, with the name exactly as you write it everywhere else.",
                    snippet=_entity_snippet(home_page, home.final_url or home_url, archetype),
                ))
            else:
                same_as = entity.get("sameAs")
                same_as = [same_as] if isinstance(same_as, str) else (same_as or [])
                found_profiles = _profiles(home_page, home.final_url or home_url)
                if same_as:
                    checks.append(_check("entity", "identity", "Structured data names the business and its profiles", "pass", summary=f"{_join(pages.types_of(entity))} “{entity['name']}”, with {_plural(len(same_as), 'sameAs link')}."))
                else:
                    checks.append(_check(
                        "entity", "identity", "Structured data names the business, without its profiles", "fail", "low",
                        summary=f"{_join(pages.types_of(entity))} “{entity['name']}” has no sameAs links.",
                        why="sameAs ties the site to its official profiles. It is how a machine tells this business from another with the same name, which is the usual cause of an assistant describing the wrong company.",
                        fix="Add a sameAs list with the official profiles." + (" These were found linked from the homepage:" if found_profiles else ""),
                        snippet=json.dumps({"sameAs": found_profiles or ["https://www.linkedin.com/company/your-company", "https://x.com/your-handle"]}, indent=2),
                    ))

        # -- identity: what this kind of business should state
        checks += _archetype_checks(archetype, all_nodes)

        # -- identity: questions and answers
        faq_schema = bool(pages.find_nodes(all_nodes, ("FAQPage",)))
        questions = max((len(pages.question_headings(p)) for p in read_pages.values()), default=0)
        if faq_schema or questions >= 3:
            how = "FAQPage structured data" if faq_schema else f"{questions} headings written as questions"
            checks.append(_check("questions", "identity", "The site answers questions in the open", "pass", summary=f"Found {how}."))
        else:
            checks.append(_check(
                "questions", "identity", "No questions answered on the pages checked", "info",
                summary=f"{_plural(questions, 'heading')} written as a question, and no FAQPage block.",
                why="People ask assistants questions. A page that states a buyer's question and answers it in the next sentence gives the assistant a passage it can lift whole.",
                fix="Where it helps a reader, add the questions buyers really ask (cost, fit, how it compares) with direct answers. Write them for people; Google warns against pages made only to catch every phrasing.",
                source=GOOGLE_AI_GUIDE,
            ))

    # -- discovery: sitemap
    real_files = [f for f in sitemaps["files"] if f["kind"] in ("urlset", "index", "text")]
    if sitemaps["locs"]:
        # Said in words that are true wherever the report is read: a hosted page has no flag to raise.
        left = f" {_plural(sitemaps['notRead'], 'more sitemap file')} not read: this check reads {max_sitemaps} at most." if sitemaps["notRead"] else ""
        named = "" if robots.sitemaps else " robots.txt does not name it; add a Sitemap line so every crawler finds it."
        if partial_sitemap_lines:
            named = (
                f" robots.txt names it as {_join(partial_sitemap_lines)}, which is not a full address. Google reads a Sitemap line"
                f" only as a full one, so write it as {_join([urllib.parse.urljoin(robots_file.final_url or origin + '/robots.txt', line) for line in partial_sitemap_lines])}."
            )
        checks.append(_check(
            "sitemap", "discovery", "The sitemap lists the site's pages", "pass",
            summary=f"{_plural(len(sitemaps['locs']), 'page')} in {_plural(len(real_files), 'sitemap file')}.{left}{named}",
            source=GOOGLE_ROBOTS_TXT if partial_sitemap_lines else GOOGLE_SITEMAPS,
        ))
    elif not answered:
        tried = _join([f"{f['url']} ({'a web page, not a sitemap' if f['kind'] == 'html' else f['status'] or f.get('error', 'no answer')})" for f in sitemaps["files"]])
        checks.append(_check(
            "sitemap", "discovery", "The sitemap could not be read", "unknown",
            summary=f"Tried {tried}. The homepage did not answer either, so this says nothing about whether the site has one.",
            fix="Run the check from a network the site answers.",
        ))
    else:
        tried = _join([f"{f['url']} ({'a web page, not a sitemap' if f['kind'] == 'html' else f['status'] or f.get('error', 'no answer')})" for f in sitemaps["files"]])
        checks.append(_check(
            "sitemap", "discovery", "No sitemap found", "fail", "low",
            summary=f"Tried {tried}.",
            why="Without a sitemap a crawler finds pages only by following links, so a page nothing links to is never found, and nothing tells it which pages changed.",
            fix="Publish /sitemap.xml listing every public page, and name it in robots.txt.",
            snippet=f"Sitemap: {origin}/sitemap.xml",
            source=GOOGLE_SITEMAPS,
        ))

    pattern = lastmod_pattern(sitemaps["lastmods"])
    if sitemaps["locs"]:
        if pattern["dated"] == 0:
            checks.append(_check(
                "sitemap_dates", "discovery", "The sitemap has no dates", "fail", "low",
                summary=f"None of the {len(sitemaps['locs']):,} pages carries a <lastmod>.",
                why="lastmod is how a crawler learns a page changed without fetching it again. Google uses it when it is consistently accurate.",
                fix="Write each page's real last change as <lastmod>, from your CMS or the file's commit date.",
                source=GOOGLE_SITEMAPS,
            ))
        elif pattern["sameDay"]:
            checks.append(_check(
                "sitemap_dates", "discovery", "Most sitemap dates are the same day", "fail", "low",
                summary=f"{pattern['topCount']:,} of {pattern['dated']:,} dated pages say {pattern['topDate']}.",
                why="Google uses lastmod only when it is consistently and verifiably accurate. One date stamped on every page at build time teaches a crawler to ignore the field, so a real update goes unnoticed.",
                fix="If those pages did not all change that day, write each page's own last change instead of the build date.",
                source=GOOGLE_SITEMAPS, evidence=pattern,
            ))
        else:
            checks.append(_check("sitemap_dates", "discovery", "Sitemap dates vary page by page", "pass", summary=f"{pattern['dated']:,} of {pattern['urls']:,} pages are dated; the most common date covers {pattern['topCount']:,}.", source=GOOGLE_SITEMAPS))

    # -- discovery: llms.txt (information only)
    llms_real = llms.status == 200 and not llms.looks_like_html()
    llms_info = {"present": llms_real, "status": llms.status, "full": llms_full.status == 200 and not llms_full.looks_like_html()}
    if llms_real:
        lines = llms.body.splitlines()
        shape = {
            "title": any(re.match(r"#\s+\S", line) for line in lines),
            "summary": any(re.match(r">\s*\S", line) for line in lines),
            "sections": sum(1 for line in lines if re.match(r"##\s+\S", line)),
            "links": len(re.findall(r"\[[^\]]+\]\([^)]+\)", llms.body)),
        }
        llms_info.update(shape)
        if shape["title"] and shape["links"]:
            checks.append(_check("llms_txt", "discovery", "llms.txt is present", "info", summary=f"{_plural(shape['sections'], 'section')} and {_plural(shape['links'], 'link')}." + (" llms-full.txt is there too." if llms_info["full"] else ""), why=LLMS_WHY, source=LLMS_TXT))
        else:
            checks.append(_check(
                "llms_txt", "discovery", "llms.txt is present but not in the usual form", "fail", "low",
                summary="It has " + ("a title" if shape["title"] else "no # title") + f" and {_plural(shape['links'], 'link')}.",
                why=LLMS_WHY, fix="The form is a # title, a > one-line summary, then ## sections of markdown links. `marsell-aeo llms` writes one from your sitemap.", source=LLMS_TXT,
            ))
    elif answered:  # a file refused along with the homepage is not a file that is missing
        checks.append(_check(
            "llms_txt", "discovery", "No llms.txt", "info",
            summary=f"{origin}/llms.txt answered {llms.status or llms.error}" + (" with a web page." if llms.status == 200 else "."),
            why=LLMS_WHY, fix=f"Optional. `marsell-aeo llms {origin}` writes a starting file from your sitemap.", source=LLMS_TXT,
        ))

    # ----------------------------------------------------------------------- the report
    return {
        "tool": {"name": "marsell-aeo", "version": __version__},
        "checkedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "origin": origin,
        "home": home.final_url or home_url,
        "archetype": archetype,
        "summary": _summary(checks),
        "checks": checks,
        "sections": section_labels,
        "bots": bot_rows,
        "subdomains": subdomains,
        "pages": page_rows,
        # known: the file was read, or is plainly absent. When false, the rows in "bots" carry no rule and mean nothing.
        "robots": {"url": f"{origin}/robots.txt", "status": robots_file.status, "real": robots_real, "known": robots_known, "sitemaps": robots.sitemaps},
        "sitemaps": {"files": sitemaps["files"], "pages": len(sitemaps["locs"]), "notRead": sitemaps["notRead"], "lastmod": pattern},
        "llmsTxt": llms_info,
        "findings": _findings(checks),
    }


def _summary(checks: List[dict]) -> dict:
    counts = {name: 0 for name in SEVERITIES + ("pass", "info", "unknown")}
    for c in checks:
        counts[c["severity"] if c["status"] == "fail" else c["status"]] += 1
    reachable = not any(c["id"] == "site_reachable" and c["status"] == "fail" for c in checks)
    # What a site that did not answer still let the check read: its robots.txt, a sitemap, a subdomain's rules.
    read = any(c["id"] != "site_reachable" and c["status"] != "unknown" for c in checks)
    return {"verdict": _verdict(counts, reachable, read), "counts": counts, "checks": len(checks)}


def _findings(checks: List[dict]) -> List[dict]:
    """The failing checks, worst first, in the shape version 1 printed, for scripts written against it."""
    failing = sorted((c for c in checks if c["status"] == "fail"), key=lambda c: SEVERITIES.index(c["severity"]))
    return [{"severity": c["severity"], "code": c["id"], "message": f"{c['title']}. {c['summary']}".strip()} for c in failing]


def leave_out(report: dict, ids: Iterable[str]) -> dict:
    """Turn the named failing checks into notes, in place, and count again.

    For a problem that is there on purpose: a preview host that marks every page noindex, a price that lives in
    an app. The check is still shown, with what it found and that it was left out, and is counted nowhere.
    """
    wanted = {str(i).strip() for i in ids if str(i).strip()}
    left = [c for c in report["checks"] if c["id"] in wanted and c["status"] == "fail"]
    for c in left:
        c.update(status="info", leftOut=c["severity"], severity=None, summary=f"Left out of this run on request. What was found: {c['summary']}")
    if left:
        report["summary"] = _summary(report["checks"])
        report["findings"] = _findings(report["checks"])
    return report


ANTHROPIC_NOTE = botlist.ANTHROPIC_DOCS  # "Please do this for every subdomain that you wish to opt out from."

LLMS_WHY = (
    "Google says its Search, AI Overviews included, does not use llms.txt, and no answer engine has said it ranks by it. "
    "Coding agents and some AI tools do read it to find a site's main pages. It costs little and decides nothing."
)


def _verdict(counts: dict, reachable: bool, read: bool = False) -> str:
    if not reachable:
        return "The homepage did not answer, so only part of the site could be checked." if read else "The site did not answer, so nothing could be checked."
    to_fix = sum(counts[s] for s in SEVERITIES)
    if counts["critical"]:
        return f"AI engines are shut out of part of this site. {_plural(counts['critical'], 'critical problem')}, {to_fix} to fix in all."
    if counts["high"]:
        return f"AI engines can reach this site, but {_plural(counts['high'], 'thing')} {'stands' if counts['high'] == 1 else 'stand'} between its pages and an answer. {to_fix} to fix in all."
    if to_fix:
        return f"AI engines can reach and read this site. {_plural(to_fix, 'smaller thing')} to fix."
    return "AI engines can reach and read this site. Nothing to fix."


def _profiles(home_page: pages.Page, home_url: str) -> List[str]:
    found: List[str] = []
    for href, _ in home_page.anchors:
        try:
            url = urllib.parse.urlparse(urllib.parse.urljoin(home_url, href))
        except ValueError:
            continue
        link_host = _bare(url.hostname or "")
        if url.scheme in ("http", "https") and any(link_host == h or link_host.endswith("." + h) for h in PROFILE_HOSTS) and url.path.strip("/"):
            clean = f"https://{url.netloc}{url.path}".rstrip("/")
            if clean not in found and "/share" not in url.path and "intent/" not in url.path:
                found.append(clean)
    return found


def _site_name(home_page: pages.Page, home_url: str) -> str:
    for key in ("og:site_name", "application-name", "apple-mobile-web-app-title"):
        if home_page.meta.get(key):
            return home_page.meta[key]
    host = _bare(urllib.parse.urlparse(home_url).hostname or "")
    if host == "localhost" or host.replace(".", "").isdigit() or ":" in host:  # no name to read from an address
        return re.split(r"\s+[|·–—-]\s+", home_page.title.strip())[0] or "Your business"
    return host.split(".")[0].capitalize()


def _entity_snippet(home_page: pages.Page, home_url: str, archetype: Optional[str]) -> str:
    kind = {"local": "LocalBusiness", "law": "LegalService", "creator": "Person", "individual": "Person", "saas": "Organization"}.get(archetype or "", "Organization")
    block: Dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": kind,
        "name": _site_name(home_page, home_url),
        "url": home_url,
    }
    if home_page.meta.get("description"):
        block["description"] = home_page.meta["description"]
    if home_page.meta.get("og:image"):
        block["image" if kind == "Person" else "logo"] = urllib.parse.urljoin(home_url, home_page.meta["og:image"])
    if kind in ("LocalBusiness", "LegalService"):
        block["telephone"] = "+1-000-000-0000"
        block["address"] = {"@type": "PostalAddress", "streetAddress": "", "addressLocality": "", "addressRegion": "", "postalCode": "", "addressCountry": ""}
        block["openingHours"] = "Mo-Fr 09:00-17:00"
    profiles = _profiles(home_page, home_url)
    if profiles:
        block["sameAs"] = profiles
    return '<script type="application/ld+json">\n' + json.dumps(block, indent=2, ensure_ascii=False) + "\n</script>"


def _archetype_checks(archetype: Optional[str], nodes: List[dict]) -> List[dict]:
    """What a business of this kind should state as facts a machine can read. Only run when the kind is given."""
    out: List[dict] = []
    if archetype in ("local", "law"):
        place = next((n for n in nodes if n.get("address") and n.get("telephone")), None)
        hours = next((n for n in nodes if n.get("openingHours") or n.get("openingHoursSpecification")), None)
        if place and hours:
            out.append(_check("local_facts", "identity", "Address, phone and hours are stated as data", "pass", summary=f"{_join(pages.types_of(place))} block with address, telephone and opening hours."))
        else:
            missing = [w for w, ok in (("an address and telephone", place), ("opening hours", hours)) if not ok]
            out.append(_check(
                "local_facts", "identity", f"Structured data is missing {_join(missing)}", "fail", "medium",
                summary="Looked for a LocalBusiness-style block on the pages checked.",
                why="For a local question (who is open now, who is near me) an assistant needs the address, the phone and the hours exactly, and the same on your site as on your Google Business Profile and directory listings. A mismatch is how wrong hours get said.",
                fix="State name, address, telephone and opening hours in a LocalBusiness block (or its closest subtype), identical to your Business Profile.",
            ))
    elif archetype == "dtc":
        products = pages.find_nodes(nodes, ("Product", "ProductGroup"))
        priced = [p for p in products if _offer_has(p, "price") or _offer_has(p, "lowPrice")]
        stocked = [p for p in products if _offer_has(p, "availability")]
        if products and priced and stocked:
            out.append(_check("product_facts", "identity", "Products state price and stock as data", "pass", summary=f"{_plural(len(products), 'Product block')} with an offer, a price and availability."))
        else:
            what = "No Product block found" if not products else "Product blocks lack " + _join([w for w, ok in (("a price", priced), ("availability", stocked)) if not ok])
            out.append(_check(
                "product_facts", "identity", what, "fail", "medium",
                summary="Looked on the homepage and the product pages found. Check one product page directly with --page /products/your-product.",
                why="Shopping answers quote price and stock. Read from Product and Offer data they are exact; read from page text they are a guess, and a wrong price or a sold-out recommendation costs the sale.",
                fix="Put Product and Offer JSON-LD in each product page's HTML with price, priceCurrency and availability. Most store platforms do this by default; a custom theme may have removed it.",
            ))
    elif archetype in ("creator", "individual"):
        people = [p for p in pages.find_nodes(nodes, ("Person",)) if p.get("name")]
        linked = [p for p in people if p.get("sameAs")]
        if linked:
            out.append(_check("person_facts", "identity", "The person is named, with their profiles", "pass", summary=f"Person “{linked[0]['name']}” with sameAs links."))
        else:
            out.append(_check(
                "person_facts", "identity", "No Person block with profile links", "fail", "medium",
                summary="Looked for a Person with sameAs on the pages checked.",
                why="A person's name is rarely theirs alone. A Person block with sameAs links to the channels and profiles is what lets an assistant tell you from someone else of the same name.",
                fix="Add a Person block to the homepage or about page: name, what you do, and sameAs links to each official profile and channel.",
            ))
    return out


def _offer_has(product: dict, key: str) -> bool:
    offers = product.get("offers")
    offers = offers if isinstance(offers, list) else [offers] if isinstance(offers, dict) else []
    return any(isinstance(o, dict) and o.get(key) not in (None, "") for o in offers)


def worst_at_or_above(report: dict, threshold: str) -> bool:
    """Whether any failing check is at least as severe as `threshold`."""
    limit = SEVERITIES.index(threshold)
    return any(c["status"] == "fail" and SEVERITIES.index(c["severity"]) <= limit for c in report["checks"])
