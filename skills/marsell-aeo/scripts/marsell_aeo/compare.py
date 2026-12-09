"""One site beside the rivals its owner names: the same crawl check, made of each, laid side by side.

Nothing is scored. Each cell is one site's own result for one check, and the lists of where a rival is ahead and
where the owner is ahead are read off those cells: a check the owner fails and a rival passes, and the reverse.
A site that did not answer the check is shown as not read, and is never counted as having nothing to fix.
"""

from __future__ import annotations

import urllib.parse
from datetime import datetime, timezone
from typing import Dict, List, Optional

from . import REPO_URL, __version__
from .bots import ROLE_LABEL, ROLE_ORDER
from .report_html import CSS, JS, SEVERITY_LABEL, _date, _headline, e, rich
from .report_text import Paint
from .sitecheck import GROUPS, SEVERITIES

# What each check asks, said the same way whatever a site's result was. (A check's own title changes with its result.)
ASKS = {
    "site_reachable": "The site answers",
    "robots_txt": "robots.txt is readable",
    "ai_search_access": "robots.txt lets every AI search crawler in",
    "ai_live_access": "robots.txt lets every AI live-answer crawler in",
    "ai_training_choice": "Training crawlers kept out (the owner's choice)",
    "subdomain_access": "Subdomains let AI crawlers in",
    "firewall": "The firewall lets AI crawlers through",
    "indexable": "No page checked is marked noindex",
    "quotable": "Pages may be quoted",
    "raw_html": "Pages carry their words in the HTML",
    "pricing_readable": "Prices are in the pricing page's HTML",
    "title_description": "The homepage has a title and a description",
    "canonical": "The canonical points to this site",
    "structured_data": "Structured data is present and valid",
    "entity": "Structured data names the business and its profiles",
    "local_facts": "Address, phone and hours are stated as data",
    "product_facts": "Products state price and stock as data",
    "person_facts": "The person is named, with their profiles",
    "questions": "The site answers questions in the open",
    "sitemap": "The sitemap lists the site's pages",
    "sitemap_dates": "Sitemap dates vary page by page",
    "llms_txt": "llms.txt",
}
STOPPED = ("blocked", "challenged")


def site_name(site: dict) -> str:
    host = urllib.parse.urlparse(site.get("home") or site.get("origin") or "").netloc or str(site.get("home") or "")
    return host[4:] if host.startswith("www.") else host


def _reachable(site: dict) -> bool:
    return not any(c["id"] == "site_reachable" and c["status"] == "fail" for c in site["checks"])


def _and(items: List[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def _shape(counts: dict) -> tuple:
    """How much stands in the way, worst first, so two sites can be put in order."""
    return tuple(counts[s] for s in SEVERITIES)


def _to_fix(counts: dict) -> int:
    return sum(counts[s] for s in SEVERITIES)


def _said(name: str, counts: dict) -> str:
    n = _to_fix(counts)
    if not n:
        return f"{name} has nothing to fix"
    worst = next(s for s in SEVERITIES if counts[s])
    return f"{name} has {n} to fix, {counts[worst]} of them {worst}" if n > counts[worst] else f"{name} has {n} to fix, {'all ' if n > 1 else ''}{worst}"


def build(sites: List[dict]) -> dict:
    """The comparison. `sites[0]` is the owner's site; the rest are the rivals, in the order they were named."""
    columns = []
    for index, site in enumerate(sites):
        counts = site["summary"]["counts"]
        columns.append({
            "name": site_name(site), "home": site.get("home"), "you": index == 0, "read": _reachable(site),
            "counts": counts, "toFix": _to_fix(counts), "verdict": site["summary"]["verdict"], "checkedAt": site.get("checkedAt"),
        })
    read = [i for i, col in enumerate(columns) if col["read"]]

    # Every check any site was given, in the report's own order.
    order: List[str] = []
    group_of: Dict[str, str] = {}
    for group, _ in GROUPS:
        for site in sites:
            for check in site["checks"]:
                if check["group"] == group and check["id"] not in group_of:
                    group_of[check["id"]] = group
                    order.append(check["id"])
    rows = []
    for check_id in order:
        cells: List[Optional[dict]] = []
        for index, site in enumerate(sites):
            check = next((c for c in site["checks"] if c["id"] == check_id), None)
            if index not in read and check_id != "site_reachable":
                cells.append(None)  # the site did not answer, so nothing was read
            elif check is None:
                cells.append({"status": "absent"})  # a check that did not apply to this site (it has no pricing page, say)
            else:
                cells.append({"status": check["status"], "severity": check["severity"], "title": check["title"], "summary": check["summary"], "fix": check["fix"], "snippet": check["snippet"], "source": check["source"], "why": check["why"]})
        given = [c for c in cells if c and c["status"] != "absent"]
        rows.append({"id": check_id, "group": group_of[check_id], "asks": ASKS.get(check_id) or next((c["title"] for c in given if c["status"] == "pass"), given[0]["title"]), "cells": cells})

    behind, ahead, shared = [], [], []
    mine = 0
    for row in rows:
        yours = row["cells"][mine]
        # A site that did not answer this check is shown as not read; it is not a site that is down for everyone.
        if yours is None or yours["status"] == "absent" or row["id"] == "site_reachable":
            continue
        others = [(i, cell) for i, cell in enumerate(row["cells"]) if i != mine and cell is not None and cell["status"] != "absent"]
        if yours["status"] == "fail":
            passing = [columns[i]["name"] for i, cell in others if cell["status"] == "pass"]
            if passing:
                behind.append({"id": row["id"], "asks": row["asks"], "yours": yours, "rivals": passing})
            elif others and all(cell["status"] == "fail" for _, cell in others):
                shared.append({"id": row["id"], "asks": row["asks"], "yours": yours})
        elif yours["status"] == "pass":
            failing = [{"name": columns[i]["name"], "severity": cell["severity"], "title": cell["title"]} for i, cell in others if cell["status"] == "fail"]
            if failing:
                ahead.append({"id": row["id"], "asks": row["asks"], "rivals": failing})
    behind.sort(key=lambda item: SEVERITIES.index(item["yours"]["severity"]))

    crawlers = []
    tokens = [b for b in (sites[0].get("bots") or [])]
    for bot in tokens:
        cells = []
        for index, site in enumerate(sites):
            row = next((b for b in site.get("bots") or [] if b["token"] == bot["token"]), None)
            if row is None or index not in read:
                cells.append(None)
                continue
            probe = row.get("probe") or {}
            door = probe if probe.get("result") in STOPPED else None
            where = sorted({b["path"] for b in row.get("blocked") or []})
            state = "blocked" if where else "turned away" if door else "allowed"
            cells.append({"state": state, "where": where, "status": door["status"] if door else None, "challenge": bool(door) and door["result"] == "challenged"})
        crawlers.append({"token": bot["token"], "role": bot["role"], "powers": bot["powers"], "docs": bot.get("docs") or "", "cells": cells})

    def fact(label: str, read_one) -> dict:
        return {"label": label, "cells": [read_one(site) if i in read else None for i, site in enumerate(sites)]}

    def schema(site: dict) -> str:
        types = (site["pages"][0]["schemaTypes"] if site.get("pages") else [])
        return ", ".join(types) if types else "none"

    facts = [
        fact("Pages listed in the sitemap", lambda s: f"{s['sitemaps']['pages']:,}" + (" and more, in files not read" if s["sitemaps"]["notRead"] else "")),
        fact("Words in the homepage's HTML, before scripts run", lambda s: f"{s['pages'][0]['words']:,}" if s.get("pages") else ""),
        fact("Structured data on the homepage", schema),
        fact("llms.txt", lambda s: "yes" if (s.get("llmsTxt") or {}).get("present") else "no"),
    ]

    return {
        "tool": {"name": "marsell-aeo", "version": __version__},
        # The page is dated by its checks, so one made later from saved checks does not claim to be newer than they are.
        "comparedAt": max([str(s["checkedAt"]) for s in sites if s.get("checkedAt")] or [datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")]),
        "sites": columns,
        "verdict": verdict(columns),
        "behind": behind, "ahead": ahead, "shared": shared,
        "checks": rows, "crawlers": crawlers, "facts": facts,
    }


def verdict(columns: List[dict]) -> List[str]:
    """Two plain sentences: where the owner's site stands, then each rival."""
    you, rivals = columns[0], columns[1:]
    if not you["read"]:
        return [f"The check did not reach {you['name']}, so there is nothing to put beside the others."]
    first = _said(you["name"], you["counts"]) + "."
    told = [_said(r["name"], r["counts"]) if r["read"] else f"{r['name']} did not answer the check" for r in rivals]
    lines = [first, "; ".join(told) + "."]
    read = [r for r in rivals if r["read"]]
    if read:
        better = [r["name"] for r in read if _shape(r["counts"]) < _shape(you["counts"])]
        worse = [r["name"] for r in read if _shape(r["counts"]) > _shape(you["counts"])]
        if better and not worse:
            lines.append(f"Every site here that answered has less in the way than {you['name']}." if len(read) > 1 else f"{better[0]} has less in the way.")
        elif worse and not better:
            lines.append(f"{you['name']} has less in the way than every site here that answered." if len(read) > 1 else f"{you['name']} has less in the way.")
        elif better:
            lines.append(f"{_and(better)} {'has' if len(better) == 1 else 'have'} less in the way than {you['name']}; {_and(worse)} {'has' if len(worse) == 1 else 'have'} more.")
    return lines


# ----------------------------------------------------------------------------- markdown


def _cell_word(cell: Optional[dict]) -> str:
    if cell is None:
        return "not read"
    if cell["status"] == "absent":
        return "does not apply"
    if cell["status"] == "pass":
        return "yes"
    if cell["status"] == "fail":
        return f"**{cell['severity']}**"
    return "note" if cell["status"] == "info" else "could not tell"


def _crawler_word(cell: Optional[dict], role: str) -> str:
    if cell is None:
        return "not read"
    if cell["state"] == "allowed":
        return "allowed"
    if cell["state"] == "blocked":
        return "kept out" if role == "training" else "**blocked**"
    return f"**{'challenge' if cell['challenge'] else 'refused'} ({cell['status']})**"


def markdown(data: dict) -> str:
    sites = data["sites"]
    you = sites[0]
    names = [s["name"] + (" (you)" if s["you"] else "") for s in sites]
    out = [f"# AI crawl check, side by side: {you['name']} and {len(sites) - 1} {'other' if len(sites) == 2 else 'others'}", ""]
    out += [f"**{' '.join(data['verdict'])}**", ""]
    out += ["| Site | To fix | Critical | High | Medium | Low | Passed |", "|---|---:|---:|---:|---:|---:|---:|"]
    for s, name in zip(sites, names):
        c = s["counts"]
        out.append(f"| {name} | {s['toFix']} | {c['critical']} | {c['high']} | {c['medium']} | {c['low']} | {c['pass']} |" if s["read"] else f"| {name} | did not answer the check | | | | | |")
    out.append("")
    if data["behind"]:
        out += ["## Where they are ahead of you", ""]
        for item in data["behind"]:
            yours = item["yours"]
            out += [f"### {yours['severity'].upper()}: {yours['title']}", "", yours["summary"], "", f"{_and(item['rivals'])} {'passes' if len(item['rivals']) == 1 else 'pass'} this check.", ""]
            if yours["fix"]:
                out += [f"**The fix.** {yours['fix']}", ""]
            if yours["snippet"]:
                out += ["```", yours["snippet"], "```", ""]
    if data["ahead"]:
        out += ["## Where you are ahead", ""]
        for item in data["ahead"]:
            out.append(f"- **{item['asks']}.** Not so for " + _and([f"{r['name']} ({r['severity']})" for r in item["rivals"]]) + ".")
        out.append("")
    if data["shared"]:
        out += ["## What no site here gets right", ""]
        for item in data["shared"]:
            out.append(f"- **{item['asks']}.** {item['yours']['summary']}")
        out.append("")
    out += ["## Check by check", "", "| Check | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for row in data["checks"]:
        out.append(f"| {row['asks']} | " + " | ".join(_cell_word(c) for c in row["cells"]) + " |")
    out += ["", "## Crawler by crawler", "", "| Crawler | Used for | " + " | ".join(names) + " |", "|---|---|" + "---|" * len(names)]
    for bot in data["crawlers"]:
        out.append(f"| {bot['token']} | {ROLE_LABEL[bot['role']]}: {bot['powers']} | " + " | ".join(_crawler_word(c, bot["role"]) for c in bot["cells"]) + " |")
    out += ["", "## A few numbers", "", "| | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for fact in data["facts"]:
        out.append(f"| {fact['label']} | " + " | ".join("not read" if c is None else str(c) for c in fact["cells"]) + " |")
    out += ["", f"Made with [marsell-aeo]({REPO_URL}) {__version__}. Each site was sent the same ordinary web requests; nothing else was read.", ""]
    return "\n".join(out)


# ----------------------------------------------------------------------------- terminal


def terminal(data: dict, paint: Optional[Paint] = None) -> str:
    p = paint or Paint()
    sites = data["sites"]
    out = ["", f"  {p.bold('marsell-aeo')} {p.dim(__version__)}  {p.dim('·' if p.unicode else '|')}  {p.bold(sites[0]['name'])} {p.dim('beside')} {p.bold(_and([s['name'] for s in sites[1:]]))}", ""]
    for line in data["verdict"]:
        out.append("  " + line)
    out.append("")
    width = max(len(s["name"]) for s in sites) + 8
    for s in sites:
        name = (s["name"] + (" (you)" if s["you"] else "")).ljust(width)
        if not s["read"]:
            out.append(f"  {name}{p.dim('did not answer the check')}")
            continue
        c = s["counts"]
        tally = [colour(f"{c[k]} {k}") for k, colour in (("critical", p.coral), ("high", p.coral), ("medium", p.amber), ("low", p.dim)) if c[k]] + [p.lime(f"{c['pass']} passed")]
        out.append(f"  {name}" + p.dim("  ").join(tally))
    out.append("")
    if data["behind"]:
        out.append("  " + p.bold("WHERE THEY ARE AHEAD OF YOU"))
        for item in data["behind"]:
            yours = item["yours"]
            colour = p.coral if yours["severity"] in ("critical", "high") else p.amber
            out.append(f"  {p.cross()} {colour(yours['severity'].upper())}  {p.bold(yours['title'])}")
            out.append("      " + p.dim(f"{_and(item['rivals'])} {'passes' if len(item['rivals']) == 1 else 'pass'} this check."))
        out.append("")
    if data["ahead"]:
        out.append("  " + p.bold("WHERE YOU ARE AHEAD"))
        for item in data["ahead"]:
            out.append(f"  {p.tick()} {item['asks']}")
            out.append("      " + p.dim("Not so for " + _and([f"{r['name']} ({r['severity']})" for r in item["rivals"]]) + "."))
        out.append("")
    out.append("  " + p.dim("The page to share: add --html compare.html."))
    out.append("")
    return "\n".join(out)


# ----------------------------------------------------------------------------- html

MORE_CSS = r"""
.sites{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}
.site{background:rgba(243,242,236,.07);border-radius:18px;padding:16px 18px;display:grid;gap:6px;min-width:0}
.site.you{background:rgba(234,250,115,.12);box-shadow:inset 0 0 0 1.5px rgba(234,250,115,.55)}
.site .who{font:600 14px/1.25 var(--body);color:#e6e5df;overflow-wrap:anywhere}
.site .who i{font-style:normal;font:700 10.5px/1 var(--body);letter-spacing:.08em;text-transform:uppercase;background:var(--lime);color:#121216;border-radius:6px;padding:3px 6px;margin-left:6px;vertical-align:middle}
.site b{font:800 clamp(30px,4.6vw,44px)/1 var(--display);letter-spacing:-.03em}
.site b small{font:600 15px/1 var(--body);color:#a7a9b0;letter-spacing:0;margin-left:6px}
.site span{font-size:13.5px;color:#c9cad0}
.site .hot{color:var(--coral)}.site .fine{color:var(--lime)}
table.cmp th{white-space:normal;vertical-align:bottom;overflow-wrap:anywhere;min-width:96px}
table.cmp th.you,table.cmp td.you{background:var(--soft)}
table.cmp th.c,table.cmp td.c{text-align:center}
table.cmp td.q{min-width:220px}
table.cmp a{text-decoration:none;border-bottom:1px solid var(--line)}
.mk{display:inline-block;font:700 12px/1 var(--body);padding:6px 9px;border-radius:99px;white-space:nowrap}
.mk.critical,.mk.high{background:var(--coral);color:#121216}.mk.medium{background:var(--peach);color:var(--ink)}.mk.low{background:var(--soft);color:var(--ink2)}
.mk.note,.mk.choice{box-shadow:inset 0 0 0 1.5px var(--line);color:var(--ink2);font-weight:600}
.who-pass{font-size:14px;color:var(--ink2)}
@media (max-width:640px){
table.cmp,table.cmp tbody,table.cmp tr{display:block}
table.cmp tr.head{display:none}
table.cmp tr{padding:12px 0;border-top:1px solid var(--line);display:grid;grid-template-columns:1fr;gap:6px}
table.cmp tr.role{padding:0;border:0}
table.cmp tr.role td{display:block;border-radius:10px;padding:9px 10px}
table.cmp td{border:0;padding:0;display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:13.5px;color:var(--ink2);text-align:left}
table.cmp td::before{content:attr(data-s);overflow-wrap:anywhere;min-width:0}
table.cmp td.q{display:block;font-size:15px;color:var(--ink);min-width:0}
table.cmp td.q::before{content:none}
table.cmp td.you{background:none;font-weight:600;color:var(--ink)}
table.cmp td.fact{align-items:flex-start}
table.cmp td.fact span{text-align:right;overflow-wrap:anywhere}}
"""


def _mark(cell: Optional[dict]) -> str:
    if cell is None:
        return '<span class="na">not read</span>'
    if cell["status"] == "absent":
        return '<span class="na" title="This check did not apply to this site">does not apply</span>'
    if cell["status"] == "pass":
        return f'<span class="yes" title="{e(cell["summary"])}">&#10003;</span>'
    if cell["status"] == "fail":
        return f'<span class="mk {cell["severity"]}" title="{e(cell["title"] + ". " + cell["summary"])}">{SEVERITY_LABEL[cell["severity"]]}</span>'
    if cell["status"] == "info":
        return f'<span class="mk note" title="{e(cell["title"] + ". " + cell["summary"])}">Note</span>'
    return f'<span class="na" title="{e(cell["summary"])}">could not tell</span>'


def _crawler_mark(cell: Optional[dict], role: str) -> str:
    if cell is None:
        return '<span class="na">not read</span>'
    if cell["state"] == "allowed":
        return '<span class="yes">&#10003;</span>'
    if cell["state"] == "blocked":
        where = e("Blocked by robots.txt on " + _and(cell["where"]))
        return f'<span class="mk choice" title="{where}">Kept out</span>' if role == "training" else f'<span class="mk critical" title="{where}">Blocked</span>'
    word = "Challenge" if cell["challenge"] else "Refused"
    return f'<span class="mk {"choice" if role == "training" else "critical"}" title="A request under this crawler\'s name did not get the page">{word} {cell["status"]}</span>'


def _table(head: str, sites: List[dict], rows: List[str]) -> str:
    cols = "".join(f'<th class="c{" you" if s["you"] else ""}">{e(s["name"])}</th>' for s in sites)
    return f'<div class="scroll"><table class="cmp"><tr class="head"><th>{e(head)}</th>{cols}</tr>{"".join(rows)}</table></div>'


def html_page(data: dict, title: str = "", theme: str = "auto", credit: bool = True) -> str:
    sites = data["sites"]
    you = sites[0]
    rivals = sites[1:]
    headline = title or you["name"]
    cards = []
    for s in sites:
        tag = "<i>You</i>" if s["you"] else ""
        if not s["read"]:
            cards.append(f'<div class="site{" you" if s["you"] else ""}"><span class="who">{e(s["name"])}{tag}</span><b>&ndash;</b><span>did not answer the check</span></div>')
            continue
        c = s["counts"]
        worst = next((k for k in SEVERITIES if c[k]), None)
        under = f'<span class="{"hot" if worst in ("critical", "high") else ""}">{c[worst]} {worst}</span>' if worst else '<span class="fine">nothing to fix</span>'
        cards.append(f'<div class="site{" you" if s["you"] else ""}"><span class="who">{e(s["name"])}{tag}</span><b>{s["toFix"]}<small>to fix</small></b>{under}<span>{c["pass"]} checks passed</span></div>')
    beside = f"beside {e(_and([r['name'] for r in rivals]))}"
    body = [
        '<main class="wrap">',
        f'<header class="top"><div class="eyebrow"><span class="dot"></span>AI crawl check, side by side<span>{e(_date(data["comparedAt"]))}</span></div>{_headline(headline)}'
        f'<p class="verdict">{beside}.<br>{"<br>".join(e(line) for line in data["verdict"])}</p><div class="sites">{"".join(cards)}</div></header>',
    ]

    if data["behind"]:
        body.append('<section id="behind"><h2>Where they are ahead of you</h2><p class="lead">Checks your site fails and a site beside it passes, worst first. Open one for its fix.</p><div class="checks">')
        for item in data["behind"]:
            yours = item["yours"]
            inner = []
            if yours["why"]:
                inner.append(f"<p><b>Why it matters.</b> {rich(yours['why'])}</p>")
            if yours["fix"]:
                inner.append(f"<p><b>The fix.</b> {rich(yours['fix'])}</p>")
            if yours["snippet"]:
                inner.append(f'<pre><button class="copy" type="button">Copy</button><code style="background:none;padding:0;color:inherit">{e(yours["snippet"])}</code></pre>')
            if yours["source"]:
                inner.append(f'<p class="muted small">Source: <a href="{e(yours["source"])}" rel="noopener">{e(yours["source"])}</a></p>')
            passes = f'{e(_and(item["rivals"]))} {"passes" if len(item["rivals"]) == 1 else "pass"} this check.'
            body.append(
                f'<details class="check fail {yours["severity"]}"{" open" if yours["severity"] in ("critical", "high") else ""}><summary><span class="st fail">!</span><span class="t">{e(yours["title"])}'
                f'<span class="found">{rich(yours["summary"])}</span><span class="found who-pass">{passes}</span></span>'
                f'<span class="sev {yours["severity"]}">{SEVERITY_LABEL[yours["severity"]]}</span></summary><div class="body">{"".join(inner)}</div></details>'
            )
        body.append("</div></section>")
    elif you["read"] and any(r["read"] for r in rivals):
        body.append('<section id="behind"><h2>Where they are ahead of you</h2><p class="lead">Nowhere. No site beside yours passes a check that yours fails.</p></section>')

    if data["ahead"] or data["shared"]:
        body.append('<section id="ahead"><div class="grid2" style="align-items:start">')
        if data["ahead"]:
            body.append('<div class="card"><h3>Where you are ahead</h3><ul class="items">' + "".join(
                f'<li><b>{e(item["asks"])}.</b><br><span class="muted small">Not so for ' + e(_and([f"{r['name']} ({r['severity']})" for r in item["rivals"]])) + ".</span></li>" for item in data["ahead"]
            ) + "</ul></div>")
        if data["shared"]:
            body.append('<div class="card"><h3>What no site here gets right</h3><ul class="items">' + "".join(
                f'<li><b>{e(item["asks"])}.</b><br><span class="muted small">Yours: {rich(item["yours"]["summary"])}</span></li>' for item in data["shared"]
            ) + "</ul></div>")
        body.append("</div></section>")

    def cells(marks: List[str], extra: str = "") -> str:
        return "".join(f'<td class="c{extra}{" you" if s["you"] else ""}" data-s="{e(s["name"])}">{mark}</td>' for s, mark in zip(sites, marks))

    rows = []
    for group, group_title in GROUPS:
        group_rows = [row for row in data["checks"] if row["group"] == group]
        if not group_rows:
            continue
        rows.append(f'<tr class="role"><td colspan="{len(sites) + 1}">{e(group_title)}</td></tr>')
        for row in group_rows:
            rows.append(f'<tr><td class="q">{e(row["asks"])}</td>{cells([_mark(c) for c in row["cells"]])}</tr>')
    body.append('<section id="checks"><h2>Check by check</h2><p class="lead">The same checks, made of each site the same way.</p><div class="card">' + _table("Check", sites, rows) + "</div></section>")

    rows = []
    for role in ROLE_ORDER:
        role_rows = [bot for bot in data["crawlers"] if bot["role"] == role]
        if not role_rows:
            continue
        rows.append(f'<tr class="role"><td colspan="{len(sites) + 1}">{e(ROLE_LABEL[role])}</td></tr>')
        for bot in role_rows:
            name = f'<a href="{e(bot["docs"])}" rel="noopener">{e(bot["token"])}</a>' if bot["docs"] else e(bot["token"])
            rows.append(f'<tr><td class="q"><b>{name}</b> <span class="muted small">{e(bot["powers"])}</span></td>{cells([_crawler_mark(c, role) for c in bot["cells"]])}</tr>')
    body.append(
        '<section id="crawlers"><h2>Crawler by crawler</h2><p class="lead">Which AI crawlers each site lets in: what its robots.txt says, and what happened when its homepage was asked for under a crawler\'s name. '
        'Keeping a training crawler out is the owner\'s choice, and is shown as one.</p><div class="card">' + _table("Crawler", sites, rows) + "</div></section>"
    )

    rows = [f'<tr><td class="q">{e(fact["label"])}</td>' + cells(['<span class="na">not read</span>' if c is None else f"<span>{e(c)}</span>" for c in fact["cells"]], " fact") + "</tr>" for fact in data["facts"]]
    body.append('<section id="numbers"><h2>A few numbers</h2><div class="card">' + _table("", sites, rows) + "</div></section>")

    cta = (
        '<div class="cta"><p><b>Want to know who AI recommends instead of you?</b>'
        "Marsell is an AI for marketing, sales and content creation. It asks ChatGPT, Claude, Gemini, Perplexity and Google AI Overviews "
        "your buyers' questions each week, shows who gets named in your place, and drafts the pages and the outreach the answers point to.</p>"
        '<a href="https://getmarsell.com">getmarsell.com</a></div>'
    ) if credit else ""
    body.append(
        f'<footer class="foot">{cta}'
        f'<p class="muted small">Made with <a href="{REPO_URL}">marsell-aeo</a> {__version__}, free and open source (MIT). '
        "Each site was sent the same ordinary web requests, and nothing else was read. A request that carries a crawler's name from this computer is not the crawler: "
        "a site that turned one away may still let the real one in.</p></footer></main>"
    )
    return (
        f'<!doctype html>\n<html lang="en"{f" data-theme={theme}" if theme in ("light", "dark") else ""}><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="robots" content="noindex"><title>AI crawl check, side by side: {e(headline)}</title><style>{CSS}{MORE_CSS}</style></head><body>'
        + "\n".join(body)
        + f"<script>{JS}</script></body></html>\n"
    )
