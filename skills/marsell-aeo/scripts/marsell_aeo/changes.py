"""What changed between two crawl checks of one site: what broke, what was fixed, which crawlers were shut out or let in.

Two saved checks are compared check by check and crawler by crawler. Nothing is judged again: a check that fails
now and did not before is new, one that failed before and passes now is fixed. A check that could not be made
this time (the site did not answer) is never called fixed.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from .sitecheck import SEVERITIES

STOPPED = ("blocked", "challenged")  # a live request that did not get the page


def _rank(severity: Optional[str]) -> int:
    return SEVERITIES.index(severity) if severity in SEVERITIES else len(SEVERITIES)


def _unreachable(site: dict) -> bool:
    return any(c["id"] == "site_reachable" and c["status"] == "fail" for c in site["checks"])


def _side(site: dict) -> dict:
    return {
        "home": site.get("home") or site.get("origin") or "",
        "checkedAt": site.get("checkedAt"),
        "version": (site.get("tool") or {}).get("version"),
        "counts": site["summary"]["counts"],
        "verdict": site["summary"]["verdict"],
    }


def _stops(bot: dict) -> dict:
    """Where robots.txt stops a crawler, and whether a request under its name was turned away."""
    probe = bot.get("probe") or {}
    return {
        "paths": sorted({b["path"] for b in bot.get("blocked") or []}),
        "rule": next((b for b in bot.get("blocked") or []), None),
        "door": probe if probe.get("result") in STOPPED else None,
    }


def _crawler_line(bot: dict, stop: dict, before: Optional[dict] = None) -> str:
    parts = []
    if stop["paths"] and (before is None or stop["paths"] != before["paths"]):
        rule = stop["rule"] or {}
        own = rule.get("via") == "explicit" and str(rule.get("group") or "").lower() == bot["token"].lower()
        group = "its own group" if own else f"the {rule.get('group')} group"
        parts.append(f"blocked by robots.txt on {_and(stop['paths'])} (`{rule.get('rule')}` in {group})")
    if stop["door"] and (before is None or not before["door"]):
        door = stop["door"]
        got = "a challenge page" if door["result"] == "challenged" else "a refusal"
        parts.append(f"a request under its name got {got} ({door['status']})")
    return _and(parts)


def _and(items: List[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def compare(before: dict, after: dict) -> dict:
    """The difference between an earlier saved check and a later one."""
    out: Dict[str, Any] = {
        "before": _side(before), "after": _side(after),
        "comparable": True, "reason": "",
        "new": [], "fixed": [], "worse": [], "better": [], "still": 0,
        "shutOut": [], "letIn": [], "training": [],
        "notes": [],
    }
    if _unreachable(before):
        out.update(comparable=False, reason="The earlier check did not reach the site, so there is nothing to compare with.")
    elif _unreachable(after):
        out.update(comparable=False, reason="This check did not reach the site, so nothing can be said to have been fixed or broken except that.")
    old_version, new_version = out["before"]["version"], out["after"]["version"]
    if old_version and new_version and old_version != new_version:
        out["notes"].append(f"The two checks were made by different versions of the tool ({old_version} and {new_version}), so a difference can come from the tool itself.")

    was = {c["id"]: c for c in before["checks"]}
    for check in after["checks"]:
        old = was.get(check["id"]) or {}
        failing, failed = check["status"] == "fail", old.get("status") == "fail"
        if failing and not failed:
            out["new"].append(check)
        elif failing and failed:
            if _rank(check["severity"]) < _rank(old["severity"]):
                out["worse"].append({"check": check, "was": old["severity"]})
            elif _rank(check["severity"]) > _rank(old["severity"]):
                out["better"].append({"check": check, "was": old["severity"]})
            else:
                out["still"] += 1
        elif failed and check["status"] in ("pass", "info") and not check.get("leftOut"):
            out["fixed"].append({"check": check, "was": old})
    if not out["comparable"]:
        out["fixed"] = []
    out["new"].sort(key=lambda c: _rank(c["severity"]))

    # Crawler by crawler, because one more crawler shut out does not change a check that was already failing.
    if out["comparable"]:
        old_bots = {b["token"]: b for b in before.get("bots") or []}
        for bot in after.get("bots") or []:
            old = old_bots.get(bot["token"])
            if not old:
                continue
            then, now = _stops(old), _stops(bot)
            newly = [p for p in now["paths"] if p not in then["paths"]]
            cleared = [p for p in then["paths"] if p not in now["paths"]]
            door_shut, door_open = bool(now["door"]) and not then["door"], bool(then["door"]) and not now["door"]
            row = {"token": bot["token"], "role": bot["role"], "powers": bot["powers"], "docs": bot.get("docs") or ""}
            if bot["role"] == "training":
                # Keeping a training crawler out is the owner's choice: said, never counted as broken.
                if newly or door_shut:
                    out["training"].append({**row, "now": "kept out"})
                elif (cleared and not now["paths"]) or door_open:
                    out["training"].append({**row, "now": "let in"})
                continue
            if newly or door_shut:
                out["shutOut"].append({**row, "how": _crawler_line(bot, now, then if then["paths"] or then["door"] else None), "paths": newly, "door": door_shut})
            elif cleared or door_open:
                still = bool(now["paths"] or now["door"])
                out["letIn"].append({**row, "paths": cleared, "door": door_open, "stillStopped": still})

    out["worstNew"] = min([c["severity"] for c in out["new"]] + [w["check"]["severity"] for w in out["worse"]], key=_rank, default=None)
    out["changed"] = bool(out["new"] or out["fixed"] or out["worse"] or out["better"] or out["shutOut"] or out["letIn"] or out["training"])
    return out


def broke_at(diff: dict, threshold: str) -> bool:
    """Whether the later check holds a problem at this severity or above that the earlier one did not."""
    return diff["worstNew"] is not None and _rank(diff["worstNew"]) <= _rank(threshold)


def headline(diff: dict) -> str:
    """One sentence on what moved."""
    if not diff["comparable"]:
        return diff["reason"]
    if not diff["changed"]:
        still = diff["still"]
        return "Nothing changed." + (f" The same {still} {'problem is' if still == 1 else 'problems are'} still there." if still else " Nothing to fix.")
    bits = []
    broke = len(diff["new"]) + len(diff["worse"])
    if broke:
        bits.append(f"{broke} new {'problem' if broke == 1 else 'problems'}")
    if diff["fixed"]:
        bits.append(f"{len(diff['fixed'])} fixed")
    if diff["better"]:
        bits.append(f"{len(diff['better'])} less severe")
    if diff["shutOut"]:
        n = len(diff["shutOut"])
        bits.append(f"{n} AI {'crawler' if n == 1 else 'crawlers'} newly shut out")
    if diff["letIn"]:
        n = len(diff["letIn"])
        bits.append(f"{n} AI {'crawler' if n == 1 else 'crawlers'} let back in")
    if not bits and diff["training"]:
        bits.append("a change to which training crawlers are kept out, which is your choice")
    return _and(bits)[:1].upper() + _and(bits)[1:] + "."


def _day(stamp: Optional[str]) -> str:
    return (stamp or "")[:10] or "an earlier check"


def markdown(diff: dict, title: str = "", fixes: bool = True, level: int = 2) -> str:
    """The difference as markdown. `fixes` adds, under each new problem, why it matters and how to fix it."""
    h = "#" * level
    out: List[str] = []
    if title:
        out += [f"{h} {title}", ""]
    out += [f"**{headline(diff)}**", ""]
    for note in diff["notes"]:
        out += [note, ""]

    crawlers = diff["shutOut"]
    if crawlers:
        out += [f"{h}# AI crawlers newly shut out", ""]
        for bot in crawlers:
            out.append(f"- **{bot['token']}** ({bot['powers']}): {bot['how']}.")
        out.append("")
    broke = [(c, None) for c in diff["new"]] + [(w["check"], w["was"]) for w in diff["worse"]]
    if broke:
        out += [f"{h}# New problems", ""]
        for check, was in broke:
            grown = f", was {was}" if was else ""
            out += [f"{h}## {check['severity'].upper()}{grown}: {check['title']}", "", check["summary"], ""]
            if fixes:
                if check["why"]:
                    out += [f"**Why it matters.** {check['why']}", ""]
                if check["fix"]:
                    out += [f"**The fix.** {check['fix']}", ""]
                if check["snippet"]:
                    out += ["```", check["snippet"], "```", ""]
                if check["source"]:
                    out += [f"Source: {check['source']}", ""]
    if diff["fixed"] or diff["better"] or diff["letIn"]:
        out += [f"{h}# Fixed", ""]
        for row in diff["fixed"]:
            out.append(f"- **{row['was']['title']}** ({row['was']['severity']}) is fixed. {row['check']['summary']}".rstrip())
        for row in diff["better"]:
            out.append(f"- **{row['check']['title']}** went from {row['was']} to {row['check']['severity']}. {row['check']['summary']}".rstrip())
        for bot in diff["letIn"]:
            where = f" on {_and(bot['paths'])}" if bot["paths"] and bot["stillStopped"] else ""
            rest = " It is still stopped elsewhere." if bot["stillStopped"] else ""
            out.append(f"- **{bot['token']}** ({bot['powers']}) is no longer stopped{where}.{rest}")
        out.append("")
    if diff["training"]:
        out += [f"{h}# Training crawlers", "", "Keeping a training crawler out is your choice, and it hides nothing from live answers.", ""]
        for bot in diff["training"]:
            out.append(f"- **{bot['token']}** ({bot['powers']}) is now {bot['now']}.")
        out.append("")
    if diff["comparable"] and diff["still"] and diff["changed"]:
        out += [f"{diff['still']} {'problem that was' if diff['still'] == 1 else 'problems that were'} there before {'is' if diff['still'] == 1 else 'are'} unchanged.", ""]
    before, after = diff["before"], diff["after"]
    out += [f"Compared: {after['home']} on {_day(after['checkedAt'])} with {before['home']} on {_day(before['checkedAt'])}.", ""]
    return "\n".join(out)


def ids(text: Iterable[str]) -> List[str]:
    """Check ids from a list that may hold several in one item, separated by spaces or commas."""
    return [part for item in text for part in str(item).replace(",", " ").split()]
