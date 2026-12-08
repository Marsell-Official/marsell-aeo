#!/usr/bin/env python3
"""Zero-dependency AEO & GEO answer scorer: decoupled cited/named/recommended, cohorts, lookalikes, and WoW diffs."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def normalize_host(url_or_domain: str) -> str:
    raw = url_or_domain.strip().lower()
    if not raw:
        return ""
    if "://" not in raw:
        raw = f"https://{raw}"
    host = urllib.parse.urlparse(raw).hostname or ""
    return host[4:] if host.startswith("www.") else host


def host_matches(candidate_url: str, target_domain: str) -> bool:
    """Exact host or subdomain match (never a substring collision like 'notexample.com')."""
    target = normalize_host(target_domain)
    host = normalize_host(candidate_url)
    if not target or not host:
        return False
    return host == target or host.endswith(f".{target}")


def load_snapshot(path: str | Path) -> tuple[str, str, list[dict[str, Any]]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, list):
        return "", "", data
    return (
        str(data.get("brand", "")),
        str(data.get("domain", "")),
        list(data.get("answers", [])),
    )


def score_answers(
    answers: list[dict[str, Any]],
    target_domain: str = "",
    prev_answers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    buyer_answers = 0
    buyer_cited = 0
    buyer_named = 0
    buyer_recommended = 0
    cited_not_recommended = 0
    vendorless_prompts: set[str] = set()
    vendorless_answers = 0
    aio_checked = 0
    aio_shown = 0

    cohorts: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"prompts": set(), "answers": 0, "cited": 0, "named": 0, "recommended": 0}
    )
    mixups: list[dict[str, Any]] = []
    fact_errors: list[dict[str, Any]] = []
    cited_pages: Counter[str] = Counter()
    cited_domains: Counter[str] = Counter()
    rival_voice: Counter[str] = Counter()

    active_buyer_prompt_ids: set[str] = set()
    buyer_prompt_rivals: dict[str, int] = defaultdict(int)
    buyer_prompt_answered: dict[str, int] = defaultdict(int)
    buyer_prompt_text: dict[str, str] = {}

    for row in answers:
        engine = str(row.get("engine", "")).lower()
        cohort = str(row.get("cohort", "category")).lower()
        is_brand_prompt = cohort == "brand" or bool(row.get("aboutYou"))
        text = str(row.get("text", "") or "").strip()
        prompt_id = str(row.get("promptId") or row.get("promptText") or "")
        prompt_text = str(row.get("promptText") or prompt_id)

        if engine in ("google_aio", "google-aio", "aio"):
            aio_checked += 1
            if not text or row.get("status") == "noanswer":
                continue
            aio_shown += 1

        # Exclude empty / unanswered responses from denominator
        if not text or row.get("status") == "noanswer":
            continue

        # Collect factual errors across BOTH brand and buyer prompts
        for wrong in row.get("wrongClaims", []) or []:
            fact_errors.append({
                "promptId": prompt_id,
                "promptText": prompt_text,
                "cohort": cohort,
                "engine": engine,
                "said": wrong.get("said", ""),
                "fact": wrong.get("fact", ""),
                "citations": list(row.get("citations", []) or []),
            })

        # Same-name lookalike exclusion: never count another business as a win
        other_brand = row.get("otherBrandMixup")
        if other_brand:
            mixups.append({
                "promptId": prompt_id,
                "promptText": prompt_text,
                "engine": engine,
                "otherBrand": other_brand,
            })
            if not is_brand_prompt:
                buyer_answers += 1
                active_buyer_prompt_ids.add(prompt_id)
                buyer_prompt_text[prompt_id] = prompt_text
                buyer_prompt_answered[prompt_id] += 1
                # An answer talking about another business with a similar name is NOT a vendorless opening.
                buyer_prompt_rivals[prompt_id] += 1
                c = cohorts[cohort]
                c["prompts"].add(prompt_id)
                c["answers"] += 1
            continue

        citations = [str(u) for u in (row.get("citations") or []) if u]
        domain = target_domain or str(row.get("targetDomain", ""))
        cited = bool(row.get("cited")) or (bool(domain) and any(host_matches(u, domain) for u in citations))
        recommended = bool(row.get("recommended"))
        # Decoupled proseNamed: silent background citations do NOT set proseNamed
        prose_named = bool(row.get("proseNamed")) or recommended

        if is_brand_prompt:
            continue

        buyer_answers += 1
        active_buyer_prompt_ids.add(prompt_id)
        buyer_prompt_text[prompt_id] = prompt_text
        buyer_prompt_answered[prompt_id] += 1

        c = cohorts[cohort]
        c["prompts"].add(prompt_id)
        c["answers"] += 1

        if cited:
            buyer_cited += 1
            c["cited"] += 1
        if prose_named:
            buyer_named += 1
            c["named"] += 1
        if recommended:
            buyer_recommended += 1
            c["recommended"] += 1
        elif cited or prose_named:
            cited_not_recommended += 1

        rivals = [str(r).strip() for r in (row.get("rivals") or []) if str(r).strip()]
        for rival in set(rivals):
            rival_voice[rival] += 1

        if rivals or recommended:
            buyer_prompt_rivals[prompt_id] += len(rivals) + (1 if recommended else 0)
        else:
            vendorless_answers += 1

        if not recommended:
            for url in citations:
                if domain and host_matches(url, domain):
                    continue
                cited_pages[url] += 1
                h = normalize_host(url)
                if h:
                    cited_domains[h] += 1

    for pid, answered_count in buyer_prompt_answered.items():
        if answered_count > 0 and buyer_prompt_rivals[pid] == 0:
            vendorless_prompts.add(buyer_prompt_text[pid])

    cohort_rows = [
        {
            "cohort": k,
            "questions": len(v["prompts"]),
            "answers": v["answers"],
            "cited": v["cited"],
            "named": v["named"],
            "recommended": v["recommended"],
        }
        for k, v in sorted(cohorts.items())
    ]

    result: dict[str, Any] = {
        "counts": {
            "buyerQuestions": len(active_buyer_prompt_ids),
            "buyerAnswers": buyer_answers,
            "cited": buyer_cited,
            "named": buyer_named,
            "recommended": buyer_recommended,
            "citedNotRecommended": cited_not_recommended,
            "vendorlessAnswers": vendorless_answers,
            "vendorlessQuestions": len(vendorless_prompts),
            "aioChecked": aio_checked,
            "aioShown": aio_shown,
        },
        "rates": {
            "citedPct": round((buyer_cited / buyer_answers) * 100, 1) if buyer_answers else 0.0,
            "namedPct": round((buyer_named / buyer_answers) * 100, 1) if buyer_answers else 0.0,
            "recommendedPct": round((buyer_recommended / buyer_answers) * 100, 1) if buyer_answers else 0.0,
            "aioTriggerPct": round((aio_shown / aio_checked) * 100, 1) if aio_checked else None,
        },
        "cohorts": cohort_rows,
        "vendorlessPrompts": sorted(vendorless_prompts),
        "mixups": mixups,
        "factErrors": fact_errors,
        "shareOfVoice": [{"brand": name, "answers": count} for name, count in rival_voice.most_common(15)],
        "topCitedPages": [{"url": url, "answers": count} for url, count in cited_pages.most_common(20)],
        "topCitedDomains": [{"domain": dom, "answers": count} for dom, count in cited_domains.most_common(15)],
    }

    if prev_answers is not None:
        # Compare only overlapping active buyer prompt IDs for fair week-over-week deltas
        prev_ids = {
            str(r.get("promptId") or r.get("promptText") or "")
            for r in prev_answers
            if str(r.get("cohort", "category")).lower() != "brand" and not r.get("aboutYou")
        }
        shared = active_buyer_prompt_ids & prev_ids
        cur_shared = score_answers(
            [r for r in answers if str(r.get("promptId") or r.get("promptText") or "") in shared],
            target_domain=target_domain,
        )
        prev_shared = score_answers(
            [r for r in prev_answers if str(r.get("promptId") or r.get("promptText") or "") in shared],
            target_domain=target_domain,
        )
        result["diff"] = {
            "sharedBuyerQuestions": len(shared),
            "citedDelta": cur_shared["counts"]["cited"] - prev_shared["counts"]["cited"],
            "namedDelta": cur_shared["counts"]["named"] - prev_shared["counts"]["named"],
            "recommendedDelta": cur_shared["counts"]["recommended"] - prev_shared["counts"]["recommended"],
            "recommendedPctDelta": round(
                cur_shared["rates"]["recommendedPct"] - prev_shared["rates"]["recommendedPct"], 1
            ),
        }

    return result


def format_markdown(report: dict[str, Any], brand: str = "") -> str:
    c = report["counts"]
    r = report["rates"]
    title = f"# AEO & GEO Score Summary: {brand}" if brand else "# AEO & GEO Score Summary"
    lines = [
        title,
        "",
        f"- **Buyer answers scored:** {c['buyerAnswers']} across {c['buyerQuestions']} buyer questions",
        f"- **Recommended:** {c['recommended']} ({r['recommendedPct']}%)",
        f"- **Named in prose:** {c['named']} ({r['namedPct']}%)",
        f"- **Site cited:** {c['cited']} ({r['citedPct']}%)",
        f"- **Cited or named, not recommended:** {c['citedNotRecommended']}",
        f"- **Vendorless buyer prompts:** {c['vendorlessQuestions']} ({c['vendorlessAnswers']} answers)",
    ]
    if c["aioChecked"]:
        lines.append(f"- **Google AI Overviews triggered:** {c['aioShown']} of {c['aioChecked']} ({r['aioTriggerPct']}%)")
    if "diff" in report:
        d = report["diff"]
        lines.append(
            f"- **Change vs previous snapshot ({d['sharedBuyerQuestions']} shared prompts):** "
            f"rec {d['recommendedDelta']:+d} ({d['recommendedPctDelta']:+.1f}pp), "
            f"named {d['namedDelta']:+d}, cited {d['citedDelta']:+d}"
        )
    if report["cohorts"]:
        lines.extend(["", "## By Cohort", "", "| Cohort | Questions | Answers | Recommended | Named | Cited |", "|---|---:|---:|---:|---:|---:|"])
        for row in report["cohorts"]:
            lines.append(
                f"| {row['cohort']} | {row['questions']} | {row['answers']} | {row['recommended']} | {row['named']} | {row['cited']} |"
            )
    if report["factErrors"]:
        lines.extend(["", "## Brand & Factual Errors", ""])
        for err in report["factErrors"]:
            lines.append(f"- **{err['engine']}** on `{err['promptText']}` said \"{err['said']}\" (confirmed fact: \"{err['fact']}\")")
    if report["mixups"]:
        lines.extend(["", "## Same-Name Brand Mix-ups (Excluded from Wins)", ""])
        for m in report["mixups"]:
            lines.append(f"- **{m['engine']}** on `{m['promptText']}` talked about **{m['otherBrand']}** instead.")
    if report["vendorlessPrompts"]:
        lines.extend(["", "## Unclaimed / Vendorless Buyer Prompts", ""])
        for p in report["vendorlessPrompts"]:
            lines.append(f"- {p}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score an exported AEO/GEO answer snapshot.")
    parser.add_argument("snapshot", help="Path to JSON snapshot file")
    parser.add_argument("--domain", default="", help="Override target domain (e.g. getmarsell.com)")
    parser.add_argument("--prev", default="", help="Optional previous snapshot JSON for week-over-week diff")
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    args = parser.parse_args(argv)

    brand, snap_domain, answers = load_snapshot(args.snapshot)
    domain = args.domain or snap_domain
    prev_answers = load_snapshot(args.prev)[2] if args.prev else None

    report = score_answers(answers, target_domain=domain, prev_answers=prev_answers)
    if args.format == "markdown":
        sys.stdout.write(format_markdown(report, brand=brand))
    else:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
