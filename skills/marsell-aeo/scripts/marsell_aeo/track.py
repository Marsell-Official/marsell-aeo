"""Tracking a site week by week, in a folder of the person's own repository.

    aeo/
      README.md       what moved, newest first (GitHub shows it when the folder is opened)
      report.html     the latest report
      badge.svg       whether AI engines can read the site, for a README
      history.json    one row for each run
      prompts.json    the questions, written once by the person
      runs/2026-12-14/site.json, answers.json, labels.json, score.json, moved.md

Every run is kept: the comparison is only as good as the history. Nothing here asks or reads anything itself;
`cli.cmd_track` runs the check, the asking and the reading, and this module keeps the folder.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import REPO_URL, __version__, changes, read_json
from . import score as scoring
from .report_text import MARK_WORD
from .sitecheck import SEVERITIES

RUNS = "runs"


def run_folder(root: Path, day: str) -> Path:
    return root / RUNS / day


def earlier(root: Path, day: str, holding: str) -> Optional[Path]:
    """The latest run before `day` that holds the named file."""
    runs = root / RUNS
    if not runs.is_dir():
        return None
    days = sorted(p.name for p in runs.iterdir() if p.is_dir() and p.name < day and (p / holding).is_file())
    return runs / days[-1] if days else None


def load_answers(folder: Path) -> Optional[dict]:
    """A run's answers with its labels laid over them, or None when the run asked nothing."""
    path = folder / "answers.json"
    if not path.is_file():
        return None
    snapshot = scoring.load_snapshot(path)
    labels = folder / "labels.json"
    if labels.is_file():
        scoring.apply_labels(snapshot["answers"], read_json(labels))
    return snapshot


def spent(folder: Path) -> Optional[float]:
    """What a run's paid calls cost, from the prices recorded with each answer and with the readings."""
    total, known = 0.0, False
    answers = folder / "answers.json"
    if answers.is_file():
        for row in (read_json(answers).get("answers") or []):
            if isinstance(row.get("costUsd"), (int, float)):
                total, known = total + row["costUsd"], True
    labels = folder / "labels.json"
    if labels.is_file():
        held = read_json(labels)
        if isinstance(held, dict) and isinstance(held.get("costUsd"), (int, float)):
            total, known = total + held["costUsd"], True
    return round(total, 4) if known else None


def date_words(day: str) -> str:
    try:
        when = datetime.strptime(day[:10], "%Y-%m-%d")
    except ValueError:
        return day
    return f"{when.day} {when.strftime('%B %Y')}"


def tally(counts: dict) -> str:
    return " · ".join([f"{counts[s]} {s}" for s in SEVERITIES if counts[s]] + [f"{counts['pass']} passed"])


def answers_line(score: dict) -> str:
    c = score["counts"]
    n = c["buyerAnswers"]
    line = f"Recommended in {c['recommended']} of {n} buyer answers, named in {c['named']}, cited in {c['cited']}."
    if c["factErrors"]:
        line += f" {c['factErrors']} wrong {'fact' if c['factErrors'] == 1 else 'facts'} said about the business."
    if c["unlabelled"]:
        line += f" {c['unlabelled']} {'answer was' if c['unlabelled'] == 1 else 'answers were'} not read, so named and recommended are undercounted."
    return line


def moved(site: dict, site_diff: Optional[dict], score: Optional[dict], before_day: Optional[str], answers_before_day: Optional[str]) -> str:
    """One run's entry in the log: what the crawl check found and what changed, then the same for the answers."""
    out = [f"**Crawl check.** {site['summary']['verdict']} {tally(site['summary']['counts'])}.", ""]
    if site_diff is None:
        out += ["This is the first run, so there is nothing to compare it with yet.", ""]
    else:
        body = changes.markdown(site_diff, fixes=False, level=3).strip().splitlines()
        # The log names the two runs by their days in its own words; the comparison's last line says the same.
        body = [line for line in body if not line.startswith("Compared: ")]
        rest = "\n".join(body[1:]).strip()
        out += [f"Since {date_words(before_day or '')}: " + (body[0].strip("*") if body else "nothing changed."), ""] + ([rest, ""] if rest else [])
    if score is not None:
        out += [f"**Answers.** {answers_line(score)}", ""]
        readers = scoring.readers_sentence(score)
        if readers:
            out += [readers, ""]
        diff = score.get("diff")
        if diff:
            better = [m for m in diff["moves"] if m["better"]]
            worse = [m for m in diff["moves"] if not m["better"]]
            out += [
                f"Since {date_words(answers_before_day or '')}, on the {diff['sharedBuyerQuestions']} questions asked both times: recommended {diff['recommendedDelta']:+d}, "
                f"named {diff['namedDelta']:+d}, cited {diff['citedDelta']:+d}. {len(better)} {'answer' if len(better) == 1 else 'answers'} moved up and {len(worse)} moved down. "
                f"Wrong facts fixed: {diff['factErrorsFixed']}. New wrong facts: {diff['factErrorsNew']}.",
                "",
            ]
            for m in diff["moves"]:
                out.append(f"- {scoring.engine_label(m['engine'])} on \"{m['prompt']}\": {MARK_WORD[m['was']]} to {MARK_WORD[m['now']]}")
            if diff["moves"]:
                out.append("")
        else:
            out += ["These are the first answers collected, so there is nothing to compare them with yet.", ""]
    return "\n".join(out).rstrip() + "\n"


def history_row(day: str, site: dict, score: Optional[dict], cost: Optional[float]) -> dict:
    counts = site["summary"]["counts"]
    row: Dict[str, Any] = {
        "date": day,
        "checkedAt": site.get("checkedAt"),
        "version": __version__,
        "site": {name: counts[name] for name in SEVERITIES + ("pass",)},
        "answers": None,
        "costUsd": cost,
    }
    if score is not None:
        c = score["counts"]
        row["answers"] = {name: c[name] for name in ("buyerQuestions", "buyerAnswers", "recommended", "named", "cited", "factErrors", "unlabelled")}
        row["answers"]["engines"] = score["engines"]
    return row


def write_history(root: Path, row: dict) -> List[dict]:
    """Add this run to history.json, in place of an earlier run of the same day. Returns every row, oldest first."""
    path = root / "history.json"
    rows: List[dict] = []
    if path.is_file():
        try:
            held = read_json(path)
            rows = [r for r in (held.get("runs") if isinstance(held, dict) else held) or [] if isinstance(r, dict) and r.get("date")]
        except (ValueError, OSError):
            rows = []
    rows = sorted([r for r in rows if r["date"] != row["date"]] + [row], key=lambda r: r["date"])
    path.write_text(json.dumps({"tool": "marsell-aeo", "runs": rows}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return rows


def readme(root: Path, name: str, rows: List[dict], badge_words: str) -> str:
    """The folder's own page: the latest state, what moved in each run (newest first), and every run in one table."""
    latest = rows[-1]
    asked = any(r.get("answers") for r in rows)
    out = [
        f"# AI visibility: {name}",
        "",
        f"![{badge_words}](badge.svg)",
        "",
        f"What AI answer engines can read on {name}" + (", and what they say when its buyers ask" if asked else "") + f". Kept by [marsell-aeo]({REPO_URL}), one run at a time.",
        "",
        f"- Latest run: {date_words(latest['date'])}.",
        "- The whole report is `report.html` in this folder. Open it in a browser.",
        "- Each run's data is in `runs/`, under its date.",
    ]
    if asked:
        out.append("- Answers differ from run to run even when nothing changed. Read one move as a hint, and a move that holds for several runs as a result.")
    out += ["", "## What moved", ""]
    for row in reversed(rows):
        entry = run_folder(root, row["date"]) / "moved.md"
        out += [f"### {date_words(row['date'])}", "", entry.read_text(encoding="utf-8").rstrip() if entry.is_file() else "This run's notes are not in the folder.", ""]
    out += ["## Every run", ""]
    head = ["Run", "To fix on the site", "Critical", "High"]
    if asked:
        head += ["Recommended", "Named", "Cited", "Wrong facts"]
    priced = any(isinstance(r.get("costUsd"), (int, float)) for r in rows)
    if priced:
        head.append("Paid calls")
    out += ["| " + " | ".join(head) + " |", "|---|" + "---:|" * (len(head) - 1)]
    for row in reversed(rows):
        site = row["site"]
        cells = [row["date"], str(sum(site[s] for s in SEVERITIES)), str(site["critical"]), str(site["high"])]
        if asked:
            a = row.get("answers")
            cells += [f"{a['recommended']} of {a['buyerAnswers']}", str(a["named"]), str(a["cited"]), str(a["factErrors"])] if a else ["", "", "", ""]
        if priced:
            cells.append(f"${row['costUsd']:.2f}" if isinstance(row.get("costUsd"), (int, float)) else "")
        out.append("| " + " | ".join(cells) + " |")
    out.append("")
    return "\n".join(out)
