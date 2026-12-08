"""What a crawler that does not run JavaScript reads in a page: its raw HTML, parsed with the standard library."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple

# Elements whose text a reader never sees. <noscript> is not one of them: a crawler that runs no scripts reads it.
_UNSEEN = {"script", "style", "template", "svg", "head", "iframe"}
# Elements that never have a closing tag, so they never change what we are inside of.
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
# The element a client-side app draws itself into.
_APP_ROOTS = {"root", "app", "__next", "__nuxt", "___gatsby", "svelte", "app-root", "main-app"}

_PRICE = re.compile(
    r"(?:[$€£¥₹]\s?\d[\d.,]*|\b\d[\d.,]*\s?(?:USD|EUR|GBP|CAD|AUD|usd|eur|gbp)\b|\b\d[\d.,]*\s?(?:/|per|a)\s?(?:mo|month|year|yr|user|seat)\b)"
)


@dataclass
class Page:
    title: str = ""
    lang: str = ""
    meta: Dict[str, str] = field(default_factory=dict)  # name or property, lower case -> content
    canonical: Optional[str] = None
    alternates: List[Dict[str, str]] = field(default_factory=list)
    headings: Dict[str, List[str]] = field(default_factory=lambda: {"h1": [], "h2": [], "h3": []})
    summaries: List[str] = field(default_factory=list)  # <summary> lines: the questions of a details-based FAQ
    anchors: List[Tuple[str, str]] = field(default_factory=list)  # (href, text)
    jsonld_raw: List[str] = field(default_factory=list)
    words: int = 0
    words_in_app_root: Optional[int] = None  # None: the page has no app root element
    text: str = ""
    scripts: int = 0

    # --- robots directives -------------------------------------------------
    def robots_directives(self, header: str = "") -> List[str]:
        """Every directive addressed to all crawlers, to Googlebot or to Bingbot: the meta tags and the X-Robots-Tag
        header (one header per line; a header may open with "googlebot:" and then speaks to that crawler only)."""
        found: List[str] = []
        for name in ("robots", "googlebot", "bingbot"):
            found += [part.strip().lower() for part in self.meta.get(name, "").split(",") if part.strip()]
        for line in header.split("\n"):
            scope = ""
            for part in line.split(","):
                part = part.strip().lower()
                if not part:
                    continue
                if ":" in part and not part.startswith(("max-", "unavailable_after")):
                    agent, _, part = part.partition(":")
                    scope, part = agent.strip(), part.strip()
                if scope in ("", "*", "googlebot", "bingbot") and part:
                    found.append(part)
        return found

    def noindex(self, header: str = "") -> bool:
        return any(d in ("noindex", "none") for d in self.robots_directives(header))

    def nosnippet(self, header: str = "") -> bool:
        directives = self.robots_directives(header)
        return "nosnippet" in directives or any(d.replace(" ", "") == "max-snippet:0" for d in directives)

    # --- structured data ---------------------------------------------------
    def jsonld(self) -> Tuple[List[dict], List[str]]:
        """Every JSON-LD node on the page, flattened out of @graph and nesting, and the blocks that do not parse."""
        nodes: List[dict] = []
        errors: List[str] = []
        for raw in self.jsonld_raw:
            text = raw.strip()
            if not text:
                continue
            try:
                data = json.loads(text)
            except ValueError as err:
                errors.append(str(err))
                continue
            _collect_nodes(data, nodes)
        return nodes, errors

    def has_price(self) -> bool:
        return bool(_PRICE.search(self.text))


def _collect_nodes(value: Any, into: List[dict]) -> None:
    if isinstance(value, list):
        for item in value:
            _collect_nodes(item, into)
    elif isinstance(value, dict):
        if "@type" in value:
            into.append(value)
        for child in value.values():
            if isinstance(child, (dict, list)):
                _collect_nodes(child, into)


def types_of(node: dict) -> List[str]:
    kind = node.get("@type")
    kinds = kind if isinstance(kind, list) else [kind]
    return [str(k).split("/")[-1].split(":")[-1] for k in kinds if k]


def find_nodes(nodes: List[dict], wanted: Tuple[str, ...]) -> List[dict]:
    lowered = {w.lower() for w in wanted}
    return [node for node in nodes if any(t.lower() in lowered for t in types_of(node))]


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.page = Page()
        self._stack: List[str] = []
        self._unseen = 0
        self._capture: Optional[Tuple[str, List[str]]] = None  # (tag, pieces) for title, headings, summary
        self._anchor: Optional[Tuple[str, List[str]]] = None
        self._jsonld: Optional[List[str]] = None
        self._root_depth: Optional[int] = None
        self._text: List[str] = []
        self._root_words = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "html" and a.get("lang"):
            self.page.lang = a["lang"]
        if tag == "meta":
            key = (a.get("name") or a.get("property") or a.get("http-equiv") or "").strip().lower()
            if key and "content" in a and key not in self.page.meta:
                self.page.meta[key] = a["content"].strip()
            return
        if tag == "link":
            rel = a.get("rel", "").lower().split()
            if "canonical" in rel and a.get("href") and self.page.canonical is None:
                self.page.canonical = a["href"].strip()
            elif "alternate" in rel and a.get("href"):
                self.page.alternates.append({"href": a["href"].strip(), "type": a.get("type", ""), "hreflang": a.get("hreflang", "")})
            return
        if tag in _VOID:
            return
        self._stack.append(tag)
        if tag == "script":
            self.page.scripts += 1
            if a.get("type", "").lower().strip() == "application/ld+json":
                self._jsonld = []
        if tag in _UNSEEN:
            self._unseen += 1
        if tag == "title" and not self.page.title:
            self._capture = ("title", [])
        elif tag in ("h1", "h2", "h3", "summary"):
            self._capture = (tag, [])
        if tag == "a" and a.get("href"):
            self._anchor = (a["href"].strip(), [])
        if self._root_depth is None and self.page.words_in_app_root is None and a.get("id", "").strip().lower() in _APP_ROOTS:
            self._root_depth = len(self._stack)
            self.page.words_in_app_root = 0

    def handle_startendtag(self, tag: str, attrs: list) -> None:
        if tag in ("meta", "link"):
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID or tag not in self._stack:
            return
        while self._stack:  # close whatever was left open inside it, as a browser does
            closed = self._stack.pop()
            if closed in _UNSEEN:
                self._unseen = max(0, self._unseen - 1)
            if closed == "script" and self._jsonld is not None:
                self.page.jsonld_raw.append("".join(self._jsonld))
                self._jsonld = None
            if self._capture and closed == self._capture[0]:
                text = " ".join("".join(self._capture[1]).split())
                if closed == "title":
                    self.page.title = text
                elif closed == "summary":
                    if text:
                        self.page.summaries.append(text)
                elif text:
                    self.page.headings[closed].append(text)
                self._capture = None
            if closed == "a" and self._anchor:
                self.page.anchors.append((self._anchor[0], " ".join("".join(self._anchor[1]).split())))
                self._anchor = None
            if self._root_depth is not None and len(self._stack) < self._root_depth:
                self._root_depth = None
            if closed == tag:
                break

    def handle_data(self, data: str) -> None:
        if self._jsonld is not None:
            self._jsonld.append(data)
            return
        if self._capture and self._capture[0] == "title":
            self._capture[1].append(data)
            return
        if self._unseen:
            return
        if self._capture:
            self._capture[1].append(data)
        if self._anchor:
            self._anchor[1].append(data)
        self._text.append(data)
        if self._root_depth is not None:
            self._root_words += len(data.split())

    def finish(self) -> Page:
        page = self.page
        page.text = " ".join(" ".join(self._text).split())
        page.words = len(page.text.split())
        if page.words_in_app_root is not None:
            page.words_in_app_root = self._root_words
        return page


def read(html: str) -> Page:
    reader = _Reader()
    try:
        reader.feed(html)
        reader.close()
    except Exception:
        pass  # a page too broken to finish parsing is read as far as it went
    return reader.finish()


def is_script_shell(page: Page) -> bool:
    """True when the HTML is an empty frame that scripts fill in later.

    The measure is the app's own root element: it is there, and it holds almost no words, on a page that has
    almost none elsewhere either. A server-rendered app has its words inside the root and is not a shell.
    """
    if page.words_in_app_root is None:
        return False
    return page.words_in_app_root < 20 and page.words < 80


_QUESTION_START = re.compile(r"^(who|what|when|where|why|how|which|can|could|do|does|is|are|will|should)\b", re.IGNORECASE)


def question_headings(page: Page) -> List[str]:
    """Headings and <summary> lines written as questions (a matter of punctuation and form, not of meaning)."""
    lines = page.headings["h2"] + page.headings["h3"] + page.summaries
    return [line for line in lines if line.rstrip().endswith("?") or _QUESTION_START.match(line.strip())]
