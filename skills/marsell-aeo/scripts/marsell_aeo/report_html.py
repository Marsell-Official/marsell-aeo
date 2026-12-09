"""The report as one self-contained HTML file: no network requests, no build step, readable with scripts off."""

from __future__ import annotations

import html
import re
from datetime import datetime
from typing import Any, List, Optional

from . import REPO_URL, __version__
from .bots import ROBOTS_NOT_READ, ROLE_LABEL, ROLE_ORDER
from .score import COHORT_LABEL, engine_label, readers_sentence, unsearched_sentence
from .sitecheck import GROUPS

MARK_LABEL = {
    "recommended": "Recommended", "named": "Named", "cited": "Cited", "absent": "Left out", "mixup": "Mixed up",
    "wrong": "Gets you wrong", "right": "Knows you", "vouches": "Vouches for you", "doubts": "Won't vouch yet",
    "noanswer": "No answer", "error": "Error",
    "unlabelled": "Not read yet",
}
SEVERITY_LABEL = {"critical": "Critical", "high": "High", "medium": "Medium", "low": "Low"}

CSS = r"""
:root{--paper:#f3f2ec;--card:#fff;--ink:#121216;--ink2:#595c64;--ink3:#8b8d94;--line:rgba(18,18,22,.1);--soft:rgba(18,18,22,.045);
--lime:#eafa73;--olive:#c4d24a;--coral:#ff6a4a;--peach:#f9d2b9;--night:#121216;--on-night:#f3f2ec;--good-ink:#3d4a00;--bad-ink:#b3300f;
--display:"Bricolage Grotesque",ui-rounded,"SF Pro Rounded","Segoe UI Variable Display","Segoe UI",system-ui,sans-serif;
--body:"DM Sans","Segoe UI Variable Text","Segoe UI",system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif;
--mono:ui-monospace,"Cascadia Code","SF Mono",Consolas,Menlo,monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){DARK}}
:root[data-theme=dark]{DARK}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.55 var(--body)}
.wrap{max-width:1080px;margin:0 auto;padding:28px 20px 64px;display:grid;gap:28px}
a{color:inherit;text-underline-offset:3px}
h1,h2,h3{font-family:var(--display);margin:0;letter-spacing:-.02em;line-height:1.1}
h2{font-size:clamp(26px,4vw,36px);font-weight:800}
h3{font-size:19px;font-weight:700}
p{margin:0}
code{font:13px/1.4 var(--mono);background:var(--soft);padding:2px 6px;border-radius:6px;word-break:break-word}
.muted{color:var(--ink2)}.small{font-size:14px}
.top{background:var(--night);color:var(--on-night);border-radius:28px;padding:clamp(24px,5vw,44px);display:grid;gap:22px}
.eyebrow{display:flex;gap:10px;align-items:center;font:600 13px/1 var(--body);letter-spacing:.09em;text-transform:uppercase;color:#c9cad0;flex-wrap:wrap}
.dot{width:10px;height:10px;border-radius:50%;background:var(--lime);display:inline-block}
.top h1{font-size:clamp(34px,7vw,68px);font-weight:800;word-break:break-word}
.top{container-type:inline-size}
.top h1{font-size:max(22px,min(clamp(34px,7vw,68px),calc(100cqw / (var(--chars,10) * .56))))}
.verdict{font-size:clamp(18px,2.4vw,23px);line-height:1.4;max-width:60ch;color:#e6e5df}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(136px,1fr));gap:12px}
.tile{background:rgba(243,242,236,.07);border-radius:18px;padding:16px 18px;display:grid;gap:4px}
.tile b{font:800 clamp(30px,4.6vw,44px)/1 var(--display);letter-spacing:-.03em}
.tile b small{font:600 15px/1 var(--body);color:#a7a9b0;letter-spacing:0;margin-left:6px}
.tile span{font-size:13.5px;color:#c9cad0}
.tile.good b{color:var(--lime)}.tile.bad b{color:var(--coral)}
section{display:grid;gap:18px}
.lead{font-size:18px;color:var(--ink2);max-width:70ch}
.card{background:var(--card);border-radius:22px;padding:clamp(18px,3vw,26px);border:1px solid var(--line);display:grid;gap:14px;min-width:0}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:18px}
.bar{display:grid;grid-template-columns:minmax(96px,150px) 1fr auto;gap:12px;align-items:center;font-size:15px}
.bar .track{height:14px;border-radius:99px;background:var(--soft);overflow:hidden}
.bar .fill{height:100%;border-radius:99px;background:var(--ink);min-width:0}
.bar.you .fill{background:var(--coral)}.bar.you .name{font-weight:700}
.bar.win .fill{background:var(--olive)}
.bar .num{font-variant-numeric:tabular-nums;color:var(--ink2);white-space:nowrap}
.bar .name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.scroll{overflow-x:auto;margin:0 -6px;padding:0 6px}
table{border-collapse:collapse;width:100%;font-size:14.5px}
th{font:600 12.5px/1.2 var(--body);letter-spacing:.06em;text-transform:uppercase;color:var(--ink2);text-align:left;padding:8px 10px;white-space:nowrap}
td{padding:9px 10px;border-top:1px solid var(--line);vertical-align:middle}
td.q{min-width:220px}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.tag{display:inline-block;font:600 11.5px/1 var(--body);letter-spacing:.05em;text-transform:uppercase;color:var(--ink2);border:1px solid var(--line);border-radius:99px;padding:4px 8px;margin-right:6px;white-space:nowrap}
.m{display:inline-block;font:600 12.5px/1 var(--body);padding:6px 10px;border-radius:99px;white-space:nowrap;border:1.5px solid transparent}
.m.recommended,.m.vouches{background:var(--lime);color:#121216}
.m.right{border-color:var(--olive);color:var(--good-ink)}
.m.named{border-color:var(--olive);color:var(--good-ink)}
.m.cited,.m.doubts{background:var(--peach);color:var(--ink)}
.m.absent{color:var(--ink2);background:var(--soft)}
.m.wrong{background:var(--coral);color:#121216}
.m.mixup{border-color:var(--coral);border-style:dashed;color:var(--bad-ink)}
.m.noanswer,.m.error,.m.unlabelled{border-color:var(--line);border-style:dotted;color:var(--ink3)}
.legend{display:flex;flex-wrap:wrap;gap:8px 14px;font-size:13.5px;color:var(--ink2);align-items:center}
.action{display:grid;gap:10px}
.action header{display:flex;gap:12px;align-items:center}
.count{font:800 20px/1 var(--display);background:var(--ink);color:var(--paper);border-radius:12px;min-width:44px;height:44px;display:grid;place-items:center;padding:0 10px;flex:none}
.count.hot{background:var(--coral);color:#121216}
ul.items{margin:0;padding:0;list-style:none;display:grid;gap:8px}
ul.items li{font-size:14.5px;padding:10px 12px;background:var(--soft);border-radius:12px;overflow-wrap:anywhere}
ul.items li b{font-weight:600}
.said{color:var(--bad-ink)}
.pills{display:flex;flex-wrap:wrap;gap:8px}
.pill{font:600 13.5px/1 var(--body);padding:8px 12px;border-radius:99px;border:1.5px solid var(--line);display:inline-flex;gap:7px;align-items:center}
.pill i{width:9px;height:9px;border-radius:50%;display:inline-block;background:var(--ink3)}
.pill.critical i,.pill.high i{background:var(--coral)}.pill.medium i{background:#f0a35e}.pill.low i{background:var(--olive)}.pill.pass i{background:var(--lime);outline:1px solid var(--olive)}
.na{color:var(--ink3)}
td.c,th.c{text-align:center}
.yes{display:inline-grid;place-items:center;width:22px;height:22px;border-radius:50%;background:var(--lime);color:#121216;font:800 12px/1 var(--body)}
.blocked{display:inline-block;font:700 12px/1 var(--body);padding:6px 9px;border-radius:99px;background:var(--coral);color:#121216;white-space:nowrap}
.blocked.choice{background:none;box-shadow:inset 0 0 0 1.5px var(--line);color:var(--ink2);font-weight:600}
table.crawlers td{padding-top:7px;padding-bottom:7px}
table.crawlers a{text-decoration:none;border-bottom:1px solid var(--line)}
tr.role td{font:700 12.5px/1 var(--body);letter-spacing:.06em;text-transform:uppercase;color:var(--ink2);background:var(--soft);border-top:0}
tr.role td:first-child{border-radius:10px 0 0 10px}tr.role td:last-child{border-radius:0 10px 10px 0}
.checks{display:grid;gap:8px}
details.check{background:var(--card);border:1px solid var(--line);border-radius:16px;overflow:hidden}
details.check>summary{list-style:none;cursor:pointer;display:grid;grid-template-columns:auto 1fr auto;gap:12px;align-items:start;padding:12px 16px}
details.check>summary::-webkit-details-marker{display:none}
details.check .t{font-weight:600;min-width:0}
details.check .found{display:block;font-weight:400;font-size:14px;color:var(--ink2);margin-top:2px;overflow-wrap:anywhere}
details.check.critical,details.check.high{border-color:var(--coral)}
details.check.medium .st{background:var(--peach);color:var(--ink)}
details.check.low .st{background:var(--soft);color:var(--ink2)}
details.check.fail .found{color:var(--ink);font-size:15px}
details.check .st{margin-top:1px}
details.check .body{padding:0 16px 16px 44px;display:grid;gap:10px;font-size:15px}
details.check .body p b{font-weight:700}
.st{width:20px;height:20px;border-radius:50%;display:grid;place-items:center;font:800 12px/1 var(--body);flex:none}
.st.pass{background:var(--lime);color:#121216}.st.fail{background:var(--coral);color:#121216}.st.info,.st.unknown{background:var(--soft);color:var(--ink2)}
.sev{font:700 11px/1 var(--body);letter-spacing:.07em;text-transform:uppercase;padding:5px 8px;border-radius:8px;white-space:nowrap}
.sev.critical,.sev.high{background:var(--coral);color:#121216}.sev.medium{background:var(--peach);color:var(--ink)}.sev.low,.sev.info{background:var(--soft);color:var(--ink2)}
pre{margin:0;background:#121216;color:#f3f2ec;border-radius:12px;padding:14px 16px;overflow-x:auto;font:13px/1.55 var(--mono);position:relative}
.copy{position:absolute;top:8px;right:8px;font:600 12px/1 var(--body);background:rgba(243,242,236,.14);color:#f3f2ec;border:0;border-radius:8px;padding:7px 9px;cursor:pointer}
.foot{display:grid;gap:14px}
.cta{background:var(--lime);color:#121216;border-radius:22px;padding:clamp(18px,3vw,26px);display:flex;flex-wrap:wrap;gap:14px;align-items:center;justify-content:space-between}
.cta p{max-width:60ch;font-size:16.5px}.cta b{font-family:var(--display);font-size:20px;display:block;margin-bottom:4px}
.cta a{background:#121216;color:#f3f2ec;text-decoration:none;font-weight:700;padding:13px 20px;border-radius:99px;white-space:nowrap}
@media (max-width:640px){.wrap{padding:14px 12px 48px;gap:22px}.top{border-radius:22px}td,th{padding:8px 7px}.m{padding:5px 8px;font-size:12px}details.check .body{padding-left:16px}.bar{grid-template-columns:minmax(80px,110px) 1fr auto}
/* The board on a phone: the question on its own line, each engine's answer under it. */
table.board,table.board tbody,table.board tr{display:block}
table.board tr:first-child{display:none}
table.board tr{padding:12px 0;border-top:1px solid var(--line);display:grid;grid-template-columns:1fr 1fr;gap:8px 10px}
table.board td{border:0;padding:0;display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:13.5px;color:var(--ink2)}
table.board td::before{content:attr(data-e)}
table.board td.q{grid-column:1/-1;display:block;font-size:15px;color:var(--ink);min-width:0}
table.board td.q::before{content:none}
table.crawlers th:nth-child(2),table.crawlers td:nth-child(2):not([colspan]){display:none}}
@media print{body{background:#fff}.top{background:#121216;-webkit-print-color-adjust:exact;print-color-adjust:exact}details.check{break-inside:avoid}.copy{display:none}}
"""

DARK = "--paper:#0e0e12;--card:#1a1a20;--ink:#f3f2ec;--ink2:#b3b4ba;--ink3:#85878f;--line:rgba(243,242,236,.13);--soft:rgba(243,242,236,.06);--night:#1a1a20;--good-ink:#eafa73;--bad-ink:#ff8c72;--peach:#5a3524"
CSS = CSS.replace("DARK", DARK)

JS = "document.addEventListener('click',function(e){var b=e.target.closest('.copy');if(!b)return;navigator.clipboard.writeText(b.parentNode.querySelector('code').innerText).then(function(){b.textContent='Copied';setTimeout(function(){b.textContent='Copy'},1400)})});"


def e(value: Any) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def rich(text: str) -> str:
    """Escaped text, with `code` spans kept as code."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", e(text))


def _date(stamp: Optional[str]) -> str:
    try:
        when = datetime.strptime((stamp or "")[:10], "%Y-%m-%d")
        return f"{when.day} {when.strftime('%B %Y')}"
    except ValueError:
        return datetime.now().strftime("%d %B %Y").lstrip("0")


def _headline(name: str) -> str:
    """The headline, most often an address. Its size follows its longest word (--chars, read by the stylesheet), so an
    address of ordinary length stays on one line on a phone. One too long for that breaks before a dot, not inside a word."""
    longest = max((len(word) for word in name.split()), default=1)
    return f'<h1 style="--chars:{longest}">{e(name).replace(".", "<wbr>.")}</h1>'


def _tile(number: Any, label: str, of: Optional[int] = None, tone: str = "") -> str:
    small = f"<small>of {of:,}</small>" if of is not None else ""
    return f'<div class="tile {tone}"><b>{e(number)}{small}</b><span>{e(label)}</span></div>'


def _bar(name: str, value: int, whole: int, cls: str = "", suffix: str = "") -> str:
    width = 0 if not whole else max(0.0, min(100.0, value / whole * 100))
    return (
        f'<div class="bar {cls}"><span class="name" title="{e(name)}">{e(name)}</span>'
        f'<span class="track"><span class="fill" style="width:{width:.1f}%;display:block"></span></span>'
        f'<span class="num">{value:,}{e(suffix)}</span></div>'
    )


def _and(items: List[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def _more(shown: int, total: int, noun: str) -> str:
    return f'<p class="muted small">and {total - shown:,} more {noun} in the JSON report.</p>' if total > shown else ""


# ----------------------------------------------------------------------------- answers


def _answers_section(score: dict) -> str:
    c = score["counts"]
    n = c["buyerAnswers"]
    engines = score["engines"]
    out: List[str] = ['<section id="answers">', "<h2>What AI says when your buyers ask</h2>"]
    names = _and([engine_label(x) for x in engines])
    lead = f"{n:,} answers to {c['buyerQuestions']:,} buyer questions, asked on {e(names)}"
    if c["brandAnswers"]:
        lead += f", and {c['brandAnswers']:,} answers to questions about the business by name"
    out.append(f'<p class="lead">{lead}.</p>')
    if c["unlabelled"]:
        out.append(f'<p class="lead"><b>{c["unlabelled"]:,} answers have not been read yet</b>, so named and recommended are undercounted. Cited is counted from the links themselves.</p>')
    if readers_sentence(score):
        out.append(f'<p class="muted">{e(readers_sentence(score))}</p>')

    if "diff" in score:
        d = score["diff"]
        better = [m for m in d["moves"] if m["better"]]
        worse = [m for m in d["moves"] if not m["better"]]
        bits = [f"recommended {d['recommendedDelta']:+d}", f"named {d['namedDelta']:+d}", f"cited {d['citedDelta']:+d}"]
        out.append('<div class="card"><h3>Since the last check</h3>')
        out.append(f'<p>On the {d["sharedBuyerQuestions"]} questions asked both times: {", ".join(bits)}. {len(better)} answers moved up, {len(worse)} moved down. Wrong facts fixed: {d["factErrorsFixed"]}; new: {d["factErrorsNew"]}.</p>')
        if d["moves"]:
            out.append('<ul class="items">' + "".join(
                f'<li><b>{e(engine_label(m["engine"]))}</b> on “{e(m["prompt"])}”: <span class="m {e(m["was"])}">{MARK_LABEL[m["was"]]}</span> to <span class="m {e(m["now"])}">{MARK_LABEL[m["now"]]}</span></li>' for m in d["moves"][:12]
            ) + "</ul>" + _more(12, len(d["moves"]), "moves"))
        out.append("</div>")

    out.append('<div class="grid2"><div class="card"><h3>From read to recommended</h3>')
    out.append(_bar("Recommended", c["recommended"], n, "win", f" of {n:,}"))
    out.append(_bar("Named", c["named"], n, "win", f" of {n:,}"))
    out.append(_bar("Cited", c["cited"], n, "win", f" of {n:,}"))
    out.append('<p class="muted small">Three different things. A link in the sources is not a mention, and a mention is not a recommendation.</p></div>')

    out.append('<div class="card"><h3>By engine</h3><div class="scroll"><table><tr><th>Engine</th><th class="num">Answers</th><th class="num">Recommended</th><th class="num">Named</th><th class="num">Cited</th></tr>')
    for row in score["byEngine"]:
        out.append(f'<tr><td>{e(engine_label(row["engine"]))}</td><td class="num">{row["answers"]}</td><td class="num">{row["recommended"]}</td><td class="num">{row["named"]}</td><td class="num">{row["cited"]}</td></tr>')
    out.append("</table></div>")
    if unsearched_sentence(score):
        out.append(f'<p class="muted small">{e(unsearched_sentence(score))}</p>')
    if c["aioChecked"]:
        out.append(f'<p class="muted small">Google showed an AI Overview on {c["aioShown"]} of {c["aioChecked"]} questions. The ones with no overview are not counted as answers.</p>')
    out.append("</div></div>")

    # The board: every question, every engine.
    out.append('<div class="card"><h3>Question by question</h3><div class="scroll"><table class="board"><tr><th>Question</th>' + "".join(f"<th>{e(engine_label(x))}</th>" for x in engines) + "</tr>")
    for row in score["board"]:
        cells = ""
        for x in engines:
            cell = row["cells"].get(x)
            label = e(engine_label(x))
            if cell is None:
                cells += f'<td data-e="{label}"><span class="na">not asked</span></td>'
            else:
                cells += f'<td data-e="{label}"><span class="m {e(cell["mark"])}" title="{e(cell["note"])}">{MARK_LABEL.get(cell["mark"], e(cell["mark"]))}</span></td>'
        out.append(f'<tr><td class="q"><span class="tag">{e(COHORT_LABEL.get(row["cohort"], row["cohort"]))}</span>{e(row["text"])}</td>{cells}</tr>')
    out.append("</table></div>")
    used = [m for m in MARK_LABEL if any(cell["mark"] == m for row in score["board"] for cell in row["cells"].values())]
    out.append('<div class="legend">' + "".join(f'<span class="m {m}">{MARK_LABEL[m]}</span>' for m in used) + "</div></div>")

    # Share of voice.
    voice = score["shareOfVoice"]
    if voice:
        top = voice[:12]
        you = next((v for v in voice if v["you"]), None)
        if you and you not in top:
            top = top[:11] + [you]
        peak = max(v["answers"] for v in voice) or 1
        out.append('<div class="card"><h3>Who gets named instead</h3>')
        out.append(f'<p class="muted small">Buyer answers that name each business, of {n:,}.</p>')
        out += [_bar(v["brand"], v["answers"], peak, "you" if v["you"] else "") for v in top]
        out.append(_more(len(top), len(voice), "businesses") + "</div>")

    # What to do.
    todo = [a for a in score["actions"] if a["count"]]
    if todo:
        out.append("<h3>What to do, most direct first</h3>")
        for action in todo:
            out.append(f'<div class="card action"><header><span class="count{" hot" if action["kind"] in ("fact", "mixup") else ""}">{action["count"]:,}</span><h3>{e(action["title"])}</h3></header><p class="muted">{e(action["how"])}</p>')
            items = action["items"]
            rows = []
            for item in items[:6]:
                if action["kind"] == "fact":
                    rows.append(f'<li><b>{e(engine_label(item["engine"]))}</b>, asked “{e(item["promptText"])}”, said: <span class="said">“{e(item["said"])}”</span><br>The fact: {e(item["fact"])}</li>')
                elif action["kind"] == "mixup":
                    rows.append(f'<li><b>{e(engine_label(item["engine"]))}</b>, asked “{e(item["promptText"])}”, answered about <b>{e(item["otherBrand"])}</b>.</li>')
                elif action["kind"] == "vacancy":
                    rows.append(f'<li><b>“{e(item["prompt"])}”</b><br><span class="muted small">No business named by {e(_and([engine_label(x) for x in item["engines"]]))}</span></li>')
                else:
                    times = f'{item["answers"]} {"answer" if item["answers"] == 1 else "answers"}'
                    rows.append(
                        f'<li><a href="{e(item["url"])}" rel="nofollow noopener"><b>{e(item.get("title") or item["url"])}</b></a><br>'
                        f'<span class="muted small">{e(item["domain"])} · {e(item["kind"])} · cited in {times} by {e(_and([engine_label(x) for x in item["engines"]]))}</span></li>'
                    )
            if rows:
                out.append('<ul class="items">' + "".join(rows) + "</ul>" + _more(len(rows), len(items), "items"))
            out.append("</div>")
    out.append("</section>")
    return "\n".join(out)


# ----------------------------------------------------------------------------- site


def _check_html(check: dict) -> str:
    status = check["status"]
    glyph = {"pass": "&#10003;", "fail": "!", "info": "i", "unknown": "?"}[status]
    sev = f'<span class="sev {check["severity"]}">{SEVERITY_LABEL[check["severity"]]}</span>' if status == "fail" else ('<span class="sev info">Note</span>' if status == "info" else "")
    body = []
    if check["why"]:
        body.append(f"<p><b>Why it matters.</b> {rich(check['why'])}</p>")
    if check["fix"]:
        body.append(f"<p><b>The fix.</b> {rich(check['fix'])}</p>")
    if check["snippet"]:
        body.append(f'<pre><button class="copy" type="button">Copy</button><code style="background:none;padding:0;color:inherit">{e(check["snippet"])}</code></pre>')
    if check["source"]:
        body.append(f'<p class="muted small">Source: <a href="{e(check["source"])}" rel="noopener">{e(check["source"])}</a></p>')
    # What was measured sits in the row itself, so a passed check still says what it found.
    found = f'<span class="found">{rich(check["summary"])}</span>' if check["summary"] else ""
    return (
        f'<details class="check {status} {check["severity"] or ""}"{" open" if status == "fail" else ""}><summary><span class="st {status}">{glyph}</span>'
        f'<span class="t">{e(check["title"])}{found}</span>{sev}</summary><div class="body">{"".join(body)}</div></details>'
    )


def _site_section(site: dict) -> str:
    counts = site["summary"]["counts"]
    out: List[str] = ['<section id="site">', "<h2>Can AI engines reach and read the site?</h2>", f'<p class="lead">{e(site["summary"]["verdict"])}</p>']
    pills = "".join(f'<span class="pill {name}"><i></i>{counts[name]} {name}</span>' for name in ("critical", "high", "medium", "low") if counts[name])
    pills += f'<span class="pill pass"><i></i>{counts["pass"]} passed</span>'
    out.append(f'<div class="pills">{pills}</div>')

    # Crawler by crawler.
    sections = site["sections"]
    probed = any(b.get("probe") for b in site["bots"])
    known = site.get("robots", {}).get("known", True)  # a report saved before 2.2.1 does not say
    if known:
        out.append('<div class="card"><h3>Crawler by crawler</h3><p class="muted small">What robots.txt says to each AI crawler, section by section' + (", and what happened when the homepage was asked for under that crawler's name" if probed else "") + ".</p>")
        out.append('<div class="scroll"><table class="crawlers"><tr><th>Crawler</th><th>Used for</th>' + "".join(f'<th class="c">{e(s)}</th>' for s in sections) + ('<th class="c">Asked as it</th>' if probed else "") + "</tr>")
    else:
        out.append(f'<div class="card"><h3>Crawler by crawler</h3><p class="muted small">{e(ROBOTS_NOT_READ)}</p>')
    span = 2 + len(sections) + (1 if probed else 0)
    for role in ROLE_ORDER if known else ():
        out.append(f'<tr class="role"><td colspan="{span}">{e(ROLE_LABEL[role])}</td></tr>')
        # Keeping a training crawler out is the owner's choice, so it is shown calmly, never as a fault.
        stop = "blocked choice" if role == "training" else "blocked"
        for bot in (b for b in site["bots"] if b["role"] == role):
            cells = ""
            for s in sections:
                v = bot["paths"].get(s) or {"allowed": True, "rule": None}
                hint = e(v.get("rule") or "no rule matches")
                cells += f'<td class="c"><span class="yes" title="Allowed: {hint}">&#10003;</span></td>' if v["allowed"] else f'<td class="c"><span class="{stop}" title="{hint}">Blocked</span></td>'
            live = ""
            if probed:
                p = bot.get("probe")
                if not p:
                    live = '<td class="c"><span class="na" title="No request was sent under this name">&ndash;</span></td>'
                elif p["result"] == "ok":
                    live = '<td class="c"><span class="yes" title="The site served the page">&#10003;</span></td>'
                elif p["result"] == "error":
                    live = '<td class="c"><span class="na">no answer</span></td>'
                else:
                    live = f'<td class="c"><span class="{stop}">{"Challenge" if p["result"] == "challenged" else "Refused"} {p["status"]}</span></td>'
            name = f'<a href="{e(bot["docs"])}" rel="noopener">{e(bot["token"])}</a>' if bot["docs"] else e(bot["token"])
            out.append(f'<tr><td><b>{name}</b></td><td class="muted">{e(bot["powers"])}</td>{cells}{live}</tr>')
    out.append("</table></div></div>" if known else "</div>")

    for group, title in GROUPS:
        group_checks = [c for c in site["checks"] if c["group"] == group]
        if not group_checks:
            continue
        order = {"fail": 0, "unknown": 1, "pass": 2, "info": 3}
        ranks = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        group_checks.sort(key=lambda c: (order[c["status"]], ranks.get(c["severity"], 9)))
        out.append(f"<h3>{e(title)}</h3><div class=\"checks\">" + "".join(_check_html(c) for c in group_checks) + "</div>")

    out.append('<div class="card"><h3>The pages read</h3><div class="scroll"><table><tr><th>Page</th><th class="num">Status</th><th class="num">Words in HTML</th><th>Structured data</th></tr>')
    for p in site["pages"]:
        types = ", ".join(p["schemaTypes"][:6]) + (f" +{len(p['schemaTypes']) - 6}" if len(p["schemaTypes"]) > 6 else "")
        flags = "".join(f' <span class="sev high">{flag}</span>' for flag, on in (("noindex", p["noindex"]), ("nosnippet", p["nosnippet"]), ("empty until scripts run", p["scriptShell"])) if on)
        out.append(f'<tr><td><a href="{e(p["url"])}" rel="noopener">{e(p["path"])}</a>{flags}</td><td class="num">{e(p["status"] or p["error"])}</td><td class="num">{p["words"]:,}</td><td class="muted">{e(types) or "none"}</td></tr>')
    out.append("</table></div></div></section>")
    return "\n".join(out)


def render(
    site: Optional[dict] = None,
    score: Optional[dict] = None,
    title: str = "",
    date: Optional[str] = None,
    theme: str = "auto",
    credit: bool = True,
) -> str:
    domain = title or (score or {}).get("brand") or (site or {}).get("home", "").split("://")[-1].rstrip("/") or (score or {}).get("domain") or "AI answer audit"
    tiles: List[str] = []
    verdicts: List[str] = []
    if score:
        c = score["counts"]
        n = c["buyerAnswers"]
        verdicts.append(
            f"Recommended in {c['recommended']:,} of {n:,} buyer answers, named in {c['named']:,}, cited in {c['cited']:,}."
            + (f" {c['factErrors']:,} wrong {'fact' if c['factErrors'] == 1 else 'facts'} said about the business." if c["factErrors"] else "")
        )
        tiles += [
            _tile(c["recommended"], "answers recommend you", n, "good" if c["recommended"] else "bad"),
            _tile(c["named"], "answers name you", n),
            _tile(c["cited"], "answers cite your site", n),
            _tile(c["factErrors"], "wrong facts said about you", None, "bad" if c["factErrors"] else "good"),
        ]
    if site:
        counts = site["summary"]["counts"]
        to_fix = sum(counts[s] for s in ("critical", "high", "medium", "low"))
        verdicts.append(site["summary"]["verdict"])
        if score:
            tiles += [_tile(counts["pass"], "site checks passed", None, "good"), _tile(to_fix, "to fix on the site", None, "bad" if counts["critical"] or counts["high"] else "")]
        else:
            tiles += [
                _tile(counts["critical"], "critical", None, "bad" if counts["critical"] else ""),
                _tile(counts["high"], "high", None, "bad" if counts["high"] else ""),
                _tile(counts["medium"] + counts["low"], "medium and low"),
                _tile(counts["pass"], "checks passed", None, "good"),
            ]
    kind = "AI answer audit" if score else "AI crawl check"
    when = _date(date or (site or {}).get("checkedAt"))
    body = [
        '<main class="wrap">',
        f'<header class="top"><div class="eyebrow"><span class="dot"></span>{kind}<span>{e(when)}</span></div>{_headline(domain)}'
        f'<p class="verdict">{"<br>".join(e(v) for v in verdicts)}</p><div class="tiles">{"".join(tiles)}</div></header>',
    ]
    if score:
        body.append(_answers_section(score))
    if site:
        body.append(_site_section(site))
    cta = (
        '<div class="cta"><p><b>Want this every week, with the work done?</b>'
        "Marsell is an AI for marketing, sales and content creation. It asks ChatGPT, Claude, Gemini, Perplexity and Google AI Overviews "
        "your buyers' questions each week, drafts the pages and the outreach the answers point to, and shows what moved.</p>"
        '<a href="https://getmarsell.com">getmarsell.com</a></div>'
    ) if credit else ""
    body.append(
        f'<footer class="foot">{cta}'
        f'<p class="muted small">Made with <a href="{REPO_URL}">marsell-aeo</a> {__version__}, free and open source (MIT). '
        "It counts what the answers say and reads what the site serves. It makes no promise about what an AI will say tomorrow.</p></footer></main>"
    )
    return (
        f'<!doctype html>\n<html lang="en"{f" data-theme={theme}" if theme in ("light", "dark") else ""}><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="robots" content="noindex"><title>{kind}: {e(domain)}</title><style>{CSS}</style></head><body>'
        + "\n".join(body)
        + f"<script>{JS}</script></body></html>\n"
    )
