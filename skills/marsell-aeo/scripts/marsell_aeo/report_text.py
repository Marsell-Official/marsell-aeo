"""The report as text: markdown for agents, pull requests and CI summaries; colour for a terminal."""

from __future__ import annotations

import os
import sys
from typing import List, Optional

from . import REPO_URL, __version__
from .bots import ROBOTS_NOT_READ, ROLE_LABEL, ROLE_ORDER
from .score import COHORT_LABEL, engine_label, readers_sentence, unsearched_sentence
from .sitecheck import GROUPS, SEVERITIES

MARK_WORD = {
    "recommended": "recommended", "named": "named", "cited": "cited", "absent": "left out", "mixup": "mixed up",
    "wrong": "gets you wrong", "right": "knows you", "vouches": "vouches for you", "doubts": "won't vouch yet",
    "noanswer": "no answer", "error": "error",
    "unlabelled": "not read yet",
}

def _and(names: List[str]) -> str:
    """A, B and C."""
    if not names:
        return "no engine"
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


# The same marks, short enough for four engines side by side in a 100-column terminal.
TERMINAL_WORD = dict(MARK_WORD, wrong="wrong fact", vouches="vouches", doubts="won't vouch", unlabelled="unread")

# ----------------------------------------------------------------------------- markdown


def site_markdown(site: dict) -> str:
    counts = site["summary"]["counts"]
    out = [
        f"# AI crawl check: {site['home']}",
        "",
        f"**{site['summary']['verdict']}**",
        "",
        " · ".join([f"{counts[s]} {s}" for s in SEVERITIES if counts[s]] + [f"{counts['pass']} passed"]),
        "",
    ]
    failing = [c for c in site["checks"] if c["status"] == "fail"]
    failing.sort(key=lambda c: SEVERITIES.index(c["severity"]))
    if failing:
        out += ["## To fix", ""]
        for c in failing:
            out += [f"### {c['severity'].upper()}: {c['title']}", "", c["summary"], ""]
            if c["why"]:
                out += [f"**Why it matters.** {c['why']}", ""]
            if c["fix"]:
                out += [f"**The fix.** {c['fix']}", ""]
            if c["snippet"]:
                out += ["```", c["snippet"], "```", ""]
            if c["source"]:
                out += [f"Source: {c['source']}", ""]
    known = site.get("robots", {}).get("known", True)  # a report saved before 2.2.1 does not say
    out += ["## Crawler by crawler", ""]
    out += ["| Crawler | Used for | " + " | ".join(site["sections"]) + " | Live request |", "|---|---|" + "---|" * (len(site["sections"]) + 1)] if known else [ROBOTS_NOT_READ]
    for role in ROLE_ORDER if known else ():
        for bot in (b for b in site["bots"] if b["role"] == role):
            cells = ["allowed" if (bot["paths"].get(s) or {"allowed": True})["allowed"] else "**blocked**" for s in site["sections"]]
            p = bot.get("probe")
            live = "not sent" if not p else {"ok": "got the page", "error": "no answer"}.get(p["result"], f"**{p['result']} ({p['status']})**")
            out.append(f"| {bot['token']} | {ROLE_LABEL[role]}: {bot['powers']} | " + " | ".join(cells) + f" | {live} |")
    out.append("")
    for group, title in GROUPS:
        rows = [c for c in site["checks"] if c["group"] == group]
        if not rows:
            continue
        out += [f"## {title}", ""]
        for c in rows:
            mark = {"pass": "✅", "fail": "❌", "info": "ℹ️", "unknown": "❔"}[c["status"]]
            sev = f" ({c['severity']})" if c["status"] == "fail" else ""
            out.append(f"- {mark} **{c['title']}**{sev}. {c['summary']}")
        out.append("")
    out += ["## Pages read", "", "| Page | Status | Words in HTML | Structured data |", "|---|---:|---:|---|"]
    for p in site["pages"]:
        out.append(f"| {p['path']} | {p['status'] or p['error']} | {p['words']:,} | {', '.join(p['schemaTypes'][:8]) or 'none'} |")
    out += ["", f"Made with [marsell-aeo]({REPO_URL}) {__version__}.", ""]
    return "\n".join(out)


def score_markdown(score: dict) -> str:
    c, r = score["counts"], score["rates"]
    n = c["buyerAnswers"]
    out = [
        f"# AI answers: {score.get('brand') or score.get('domain') or 'score'}",
        "",
        f"{n} answers to {c['buyerQuestions']} buyer questions on {_and([engine_label(e) for e in score['engines']])}.",
        "",
        f"- **Recommended:** {c['recommended']} of {n} ({r['recommendedPct']}%)",
        f"- **Named in the answer:** {c['named']} of {n} ({r['namedPct']}%)",
        f"- **Site cited:** {c['cited']} of {n} ({r['citedPct']}%)",
        f"- **Read or named, not recommended:** {c['citedNotRecommended']}",
        f"- **Questions where no business was named:** {c['vendorlessQuestions']}",
        f"- **Wrong facts said about the business:** {c['factErrors']}",
    ]
    if c["aioChecked"]:
        out.append(f"- **Google AI Overviews shown:** {c['aioShown']} of {c['aioChecked']} ({r['aioTriggerPct']}%). The rest are not counted as answers.")
    if c["unlabelled"]:
        out.append(f"- **Not read yet:** {c['unlabelled']} answers have no labels, so named and recommended are undercounted.")
    if unsearched_sentence(score):
        out.append(f"- **No web search:** {unsearched_sentence(score)}")
    if readers_sentence(score):
        out.append(f"- **Read by a model:** {readers_sentence(score)}")
    if c["errors"]:
        out.append(f"- **Errors:** {c['errors']} calls failed and are not counted.")
    if "diff" in score:
        d = score["diff"]
        out.append(f"- **Since the last check** ({d['sharedBuyerQuestions']} shared questions): recommended {d['recommendedDelta']:+d} ({d['recommendedPctDelta']:+.1f} points), named {d['namedDelta']:+d}, cited {d['citedDelta']:+d}; wrong facts fixed {d['factErrorsFixed']}, new {d['factErrorsNew']}.")
    out += ["", "## Question by question", "", "| Question | " + " | ".join(engine_label(e) for e in score["engines"]) + " |", "|---|" + "---|" * len(score["engines"])]
    for row in score["board"]:
        cells = [str(MARK_WORD.get(row["cells"][e]["mark"], row["cells"][e]["mark"])) if e in row["cells"] else "not asked" for e in score["engines"]]
        out.append(f"| ({COHORT_LABEL.get(row['cohort'], row['cohort'])}) {row['text']} | " + " | ".join(cells) + " |")
    if score["cohorts"]:
        out += ["", "## By kind of question", "", "| Kind | Questions | Answers | Recommended | Named | Cited |", "|---|---:|---:|---:|---:|---:|"]
        for row in score["cohorts"]:
            out.append(f"| {COHORT_LABEL.get(row['cohort'], row['cohort'])} | {row['questions']} | {row['answers']} | {row['recommended']} | {row['named']} | {row['cited']} |")
    if score["shareOfVoice"]:
        out += ["", "## Who gets named", "", "| Business | Buyer answers naming it |", "|---|---:|"]
        for v in score["shareOfVoice"][:15]:
            out.append(f"| {'**' + v['brand'] + ' (you)**' if v['you'] else v['brand']} | {v['answers']} |")
        if len(score["shareOfVoice"]) > 15:
            out.append(f"| and {len(score['shareOfVoice']) - 15} more | |")
    todo = [a for a in score["actions"] if a["count"]]
    if todo:
        out += ["", "## What to do, most direct first", ""]
        for a in todo:
            out += [f"### {a['title']} ({a['count']})", "", a["how"], ""]
            for item in a["items"][:8]:
                if a["kind"] == "fact":
                    out.append(f"- {engine_label(item['engine'])}, asked \"{item['promptText']}\", said \"{item['said']}\". The fact: {item['fact']}")
                elif a["kind"] == "mixup":
                    out.append(f"- {engine_label(item['engine'])}, asked \"{item['promptText']}\", answered about {item['otherBrand']}.")
                elif a["kind"] == "vacancy":
                    out.append(f"- \"{item['prompt']}\" (no business named by {', '.join(engine_label(e) for e in item['engines'])})")
                else:
                    out.append(f"- {item['url']} ({item['kind']}, {item['answers']} answers, {', '.join(engine_label(e) for e in item['engines'])})")
            if len(a["items"]) > 8:
                out.append(f"- and {len(a['items']) - 8} more in the JSON report")
            out.append("")
    out += [f"Made with [marsell-aeo]({REPO_URL}) {__version__}.", ""]
    return "\n".join(out)


# ----------------------------------------------------------------------------- terminal


def _windows_colour() -> None:
    """Ask the Windows console to read colour codes (it does not by default in older hosts)."""
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except Exception:
        pass


class Paint:
    """Colour when the output is a terminal that takes it; plain text everywhere else."""

    def __init__(self, stream=None, force: Optional[bool] = None) -> None:
        stream = stream or sys.stdout
        if force is None:
            force = bool(getattr(stream, "isatty", lambda: False)()) and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb"
            if os.environ.get("FORCE_COLOR"):
                force = True
        self.on = bool(force)
        if self.on and os.name == "nt":
            _windows_colour()
        encoding = (getattr(stream, "encoding", "") or "").lower()
        self.unicode = "utf" in encoding

    def _wrap(self, code: str, text: str) -> str:
        return f"\x1b[{code}m{text}\x1b[0m" if self.on else text

    def lime(self, t: str) -> str: return self._wrap("38;2;234;250;115", t)
    def coral(self, t: str) -> str: return self._wrap("38;2;255;106;74", t)
    def amber(self, t: str) -> str: return self._wrap("38;2;240;163;94", t)
    def dim(self, t: str) -> str: return self._wrap("2", t)
    def bold(self, t: str) -> str: return self._wrap("1", t)

    def tick(self) -> str: return self.lime("✓" if self.unicode else "ok")
    def cross(self) -> str: return self.coral("✗" if self.unicode else "x")
    def note(self) -> str: return self.dim("·" if self.unicode else "-")


def _wrap(text: str, width: int, indent: str) -> List[str]:
    words, lines, line = text.split(), [], ""
    for word in words:
        if line and len(line) + 1 + len(word) > width:
            lines.append(indent + line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        lines.append(indent + line)
    return lines


def site_terminal(site: dict, paint: Optional[Paint] = None, verbose: bool = False) -> str:
    p = paint or Paint()
    counts = site["summary"]["counts"]
    bad = counts["critical"] or counts["high"]
    out = ["", f"  {p.bold('marsell-aeo')} {p.dim(__version__)}  {p.dim('·' if p.unicode else '|')}  {p.bold(site['home'])}", ""]
    out.append("  " + (p.coral if bad else p.lime)(site["summary"]["verdict"]))
    tally = []
    for name, colour in (("critical", p.coral), ("high", p.coral), ("medium", p.amber), ("low", p.dim)):
        if counts[name]:
            tally.append(colour(f"{counts[name]} {name}"))
    tally.append(p.lime(f"{counts['pass']} passed"))
    out += ["  " + p.dim("  ").join(tally), ""]

    # crawler table
    sections = site["sections"][:5]
    name_w = max(len(b["token"]) for b in site["bots"]) + 2
    col_w = [max(len(s), 7) + 2 for s in sections]
    probed = any(b.get("probe") for b in site["bots"])
    def stopped(bot: dict) -> bool:
        return bool(bot["blocked"]) or (bot.get("probe") or {}).get("result") in ("blocked", "challenged")

    # A crawler that is let in everywhere has nothing to show: the table lists the ones that are stopped somewhere.
    known = site.get("robots", {}).get("known", True)  # a report saved before 2.2.1 does not say
    listed = [b for b in site["bots"] if known and (verbose or stopped(b))]
    quiet = len(site["bots"]) - len(listed) if known else 0
    out.append("  " + p.bold("CRAWLER BY CRAWLER") + p.dim("  what robots.txt tells each one"))
    if not known:
        out.append("  " + p.dim(ROBOTS_NOT_READ))
    if listed:
        out.append("  " + " " * name_w + "".join(s.ljust(w) for s, w in zip(sections, col_w)) + ("asked as that crawler" if probed else ""))
    for role in ROLE_ORDER:
        if any(b["role"] == role for b in listed):
            out.append("  " + p.dim(ROLE_LABEL[role]))
        for bot in (b for b in listed if b["role"] == role):
            line = "  " + bot["token"].ljust(name_w)
            for s, w in zip(sections, col_w):
                allowed = (bot["paths"].get(s) or {"allowed": True})["allowed"]
                word = "allowed" if allowed else "BLOCKED"
                # Keeping a training crawler out is the owner's choice: shown, not flagged.
                line += (p.lime if allowed else p.dim if role == "training" else p.coral)(word) + " " * (w - len(word))
            if probed:
                pr = bot.get("probe")
                if not pr:
                    line += p.dim("not sent")
                elif pr["result"] == "ok":
                    line += p.lime("got the page")
                elif pr["result"] == "error":
                    line += p.dim("no answer")
                else:
                    line += p.coral(f"{pr['result']} ({pr['status']})")
            out.append(line)
    if quiet:
        rest = "All" if not listed else "The other"
        asked = sum(1 for b in site["bots"] if not stopped(b) and (b.get("probe") or {}).get("result") == "ok")
        served = f"{asked} of them were asked for the homepage by name, and each got it. " if asked else ""
        out.append("  " + p.lime(f"{rest} {quiet} AI crawlers are allowed everywhere."))
        out.append("  " + p.dim(served + "List them all: --verbose."))
    if listed and len(site["sections"]) > 5:
        more = len(site["sections"]) - 5
        out.append("  " + p.dim(f"{more} more {'section' if more == 1 else 'sections'} in the HTML and JSON reports."))
    out.append("")

    for group, title in GROUPS:
        rows = [c for c in site["checks"] if c["group"] == group]
        if not rows:
            continue
        out.append("  " + p.bold(title.upper()))
        for c in rows:
            if c["status"] == "pass":
                out.append(f"  {p.tick()} {c['title']}")
                if verbose:
                    out += [p.dim(l) for l in _wrap(c["summary"], 92, "      ")]
            elif c["status"] == "fail":
                colour = p.coral if c["severity"] in ("critical", "high") else p.amber
                out.append(f"  {p.cross()} {colour(c['severity'].upper())}  {p.bold(c['title'])}")
                out += _wrap(c["summary"], 92, "      ")
                if c["why"] and verbose:
                    out += [p.dim(l) for l in _wrap("Why: " + c["why"], 92, "      ")]
                if c["fix"]:
                    out += _wrap("Fix: " + c["fix"], 92, "      ")
                for line in (c["snippet"].splitlines() if c["snippet"] else []):
                    out.append(("        " + p.lime(line)).rstrip())
                if c["source"] and verbose:
                    out.append("      " + p.dim("Source: " + c["source"]))
            else:
                out.append(f"  {p.note()} {c['title']}")
                out += [p.dim(l) for l in _wrap(c["summary"], 92, "      ")]
        out.append("")
    out.append("  " + p.dim("The page to share: add --html report.html. Why each one matters, with its source: add --verbose."))
    out.append("")
    return "\n".join(out)


def score_terminal(score: dict, paint: Optional[Paint] = None) -> str:
    p = paint or Paint()
    c = score["counts"]
    n = c["buyerAnswers"]
    engines = score["engines"]
    out = ["", f"  {p.bold('marsell-aeo')} {p.dim(__version__)}  {p.dim('·' if p.unicode else '|')}  {p.bold(score.get('brand') or score.get('domain') or 'answers')}", ""]
    out.append(f"  {n} answers to {c['buyerQuestions']} buyer questions on {_and([engine_label(e) for e in engines])}.")
    out.append("")

    def meter(label: str, value: int) -> str:
        width = 28
        filled = 0 if not n else round(value / n * width)
        bar = ("█" if p.unicode else "#") * filled + ("░" if p.unicode else ".") * (width - filled)
        return f"  {label.ljust(14)}{(p.lime if value else p.dim)(bar)}  {value} of {n}"

    out += [meter("Recommended", c["recommended"]), meter("Named", c["named"]), meter("Cited", c["cited"]), ""]
    if c["unlabelled"]:
        out += ["  " + p.amber(f"{c['unlabelled']} answers have no labels yet, so named and recommended are undercounted."), ""]
    for sentence in (unsearched_sentence(score), readers_sentence(score)):
        if sentence:
            out += [p.dim(line) for line in _wrap(sentence, 96, "  ")] + [""]

    q_w =min(42, max(len(r["text"]) for r in score["board"]) + 2) if score["board"] else 20
    words = [str(TERMINAL_WORD.get(cell["mark"], cell["mark"])) for row in score["board"] for cell in row["cells"].values()]
    widest = max([len(w) for w in words] + [9])
    e_w = [max(len(engine_label(e)), widest) + 2 for e in engines]
    out.append("  " + p.bold("QUESTION BY QUESTION"))
    out.append("  " + " " * q_w + "".join(engine_label(e).ljust(w) for e, w in zip(engines, e_w)))
    for row in score["board"]:
        text = row["text"] if len(row["text"]) < q_w - 1 else row["text"][: q_w - 4] + "..."
        line = "  " + text.ljust(q_w)
        for e, w in zip(engines, e_w):
            mark = row["cells"][e]["mark"] if e in row["cells"] else None
            word = str(TERMINAL_WORD.get(mark, mark)) if mark else "not asked"
            colour = p.lime if mark in ("recommended", "named", "right", "vouches") else p.coral if mark in ("wrong", "mixup") else p.amber if mark in ("cited", "doubts") else p.dim
            line += colour(word) + " " * max(1, w - len(word))
        out.append(line)
    out.append("")
    if score["shareOfVoice"]:
        out.append("  " + p.bold("WHO GETS NAMED"))
        peak = max(v["answers"] for v in score["shareOfVoice"]) or 1
        shown = score["shareOfVoice"][:8]
        you = next((v for v in score["shareOfVoice"] if v["you"]), None)
        if you and you not in shown:
            shown = shown[:7] + [you]
        for v in shown:
            bar = ("█" if p.unicode else "#") * max(0, round(v["answers"] / peak * 24))
            name = (v["brand"] + " (you)") if v["you"] else v["brand"]
            out.append(f"  {name[:24].ljust(26)}{(p.coral if v['you'] else p.dim)(bar)} {v['answers']}")
        out.append("")
    todo = [a for a in score["actions"] if a["count"]]
    if todo:
        out.append("  " + p.bold("WHAT TO DO, MOST DIRECT FIRST"))
        for a in todo:
            out.append(f"  {(p.coral if a['kind'] in ('fact', 'mixup') else p.lime)(str(a['count']).rjust(4))}  {a['title']}")
        out.append("")
    out.append("  " + p.dim("Full report: add --html report.html."))
    out.append("")
    return "\n".join(out)
