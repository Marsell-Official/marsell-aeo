"""Score a set of AI answers: who was cited, who was named, who was recommended, and what to do about it.

The scorer counts. It never decides what an answer means: whether an answer recommends the business, names it,
or gets a fact wrong is a reading, made by whoever labelled the answers (see SKILL.md, step 4). The one thing
counted from the text itself is a citation, because a link to a domain is a fact about characters.
"""

from __future__ import annotations

import re
import urllib.parse
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional

from . import read_json

ENGINE_ALIASES = {
    "openai": "chatgpt", "chatgpt": "chatgpt", "gpt": "chatgpt",
    "anthropic": "claude", "claude": "claude",
    "google": "gemini", "gemini": "gemini",
    "perplexity": "perplexity", "sonar": "perplexity",
    "google_aio": "google_aio", "google-aio": "google_aio", "aio": "google_aio", "ai_overviews": "google_aio",
    "copilot": "copilot", "bing": "copilot", "grok": "grok", "xai": "grok", "meta": "meta_ai", "meta_ai": "meta_ai",
    "mistral": "mistral", "deepseek": "deepseek",
}
ENGINE_LABEL = {
    "chatgpt": "ChatGPT", "claude": "Claude", "gemini": "Gemini", "perplexity": "Perplexity",
    "google_aio": "AI Overviews", "copilot": "Copilot", "grok": "Grok", "meta_ai": "Meta AI",
    "mistral": "Mistral", "deepseek": "DeepSeek",
}
ENGINE_ORDER = ("chatgpt", "claude", "gemini", "perplexity", "google_aio", "copilot", "grok", "meta_ai", "mistral", "deepseek")
COHORT_LABEL = {"category": "Category", "job": "Problem", "rival": "Comparison", "place": "Local", "brand": "About you"}
COHORT_ORDER = ("category", "job", "rival", "place", "brand")
LABEL_KEYS = ("recommended", "proseNamed", "rivals", "otherBrandMixup", "wrongClaims")

# What a cited page is, where its address alone says so.
ADDRESS_KINDS = (
    ("thread", ("reddit.com", "quora.com", "news.ycombinator.com", "stackexchange.com", "stackoverflow.com", "indiehackers.com")),
    ("video", ("youtube.com", "youtu.be", "tiktok.com", "vimeo.com")),
    ("review site", ("g2.com", "capterra.com", "trustpilot.com", "yelp.com", "tripadvisor.com", "getapp.com", "softwareadvice.com", "producthunt.com", "trustradius.com", "avvo.com", "clutch.co")),
    ("reference", ("wikipedia.org", "wikidata.org")),
    ("social", ("linkedin.com", "x.com", "twitter.com", "facebook.com", "instagram.com", "threads.net", "medium.com", "substack.com")),
)


def engine_id(name: Any) -> str:
    key = str(name or "").strip().lower().replace(" ", "_")
    return ENGINE_ALIASES.get(key, key or "unknown")


def engine_label(engine: str) -> str:
    return ENGINE_LABEL.get(engine, engine.replace("_", " ").title())


def normalize_host(url_or_domain: str) -> str:
    raw = str(url_or_domain or "").strip().lower()
    if not raw:
        return ""
    if "://" not in raw:
        raw = f"https://{raw}"
    try:
        host = urllib.parse.urlparse(raw).hostname or ""
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def host_matches(candidate_url: str, target_domain: str) -> bool:
    """The exact host or one of its subdomains, never a lookalike such as notexample.com."""
    target = normalize_host(target_domain)
    host = normalize_host(candidate_url)
    return bool(target and host) and (host == target or host.endswith(f".{target}"))


def address_kind(url: str) -> Optional[str]:
    host = normalize_host(url)
    for kind, hosts in ADDRESS_KINDS:
        if any(host == h or host.endswith("." + h) for h in hosts):
            return kind
    return None


# Gemini cites Google redirect links (https://vertexaisearch.cloud.google.com/grounding-api-redirect/...). The
# address names Google, not the page, and the citation's title is the cited site ("g2.com"). `ask` replaces each
# with the page it leads to; one that was pasted in, or could not be followed, is counted for the site it names.
GOOGLE_REDIRECT_HOST = "vertexaisearch.cloud.google.com"
_SITE_NAME = re.compile(r"^(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,})$", re.IGNORECASE)


def is_redirect_link(url: str) -> bool:
    host = normalize_host(url)
    return host == GOOGLE_REDIRECT_HOST or host.endswith("." + GOOGLE_REDIRECT_HOST)


def site_from_title(title: Any) -> str:
    """A title that is a site and nothing else ("rightfeature.com", "www.g2.com"), as a bare host, or ""."""
    match = _SITE_NAME.match(str(title or "").strip())
    return match.group(1).lower() if match else ""


def citation_site(citation: dict) -> str:
    """The site a citation points at: its own host, or for a Google redirect link the site it names. "" when unknown."""
    if citation.get("site"):
        return normalize_host(str(citation["site"]))
    if is_redirect_link(citation.get("url", "")):
        return site_from_title(citation.get("title"))
    return normalize_host(citation.get("url", ""))


def clean_url(url: str) -> str:
    """The address without the tracking tags an engine adds to it (ChatGPT adds utm_source=openai to every page it
    cites), so one page cited by two engines is counted as one page."""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return url
    if "utm_" not in parts.query.lower():
        return url
    kept = [pair for pair in parts.query.split("&") if pair and not pair.lower().startswith("utm_")]
    return urllib.parse.urlunsplit(parts._replace(query="&".join(kept)))


def _citations(row: dict) -> List[dict]:
    out: List[dict] = []
    seen = set()
    for item in row.get("citations") or []:
        if isinstance(item, str) and item.strip():
            item = {"url": item.strip()}
        if not (isinstance(item, dict) and item.get("url")):
            continue
        cite = {k: v for k, v in item.items() if k in ("url", "title", "kind", "site") and v}
        cite["url"] = clean_url(str(cite["url"]).strip())
        site = citation_site(cite)
        if is_redirect_link(cite["url"]) and site:
            # The link itself opens for a short while and names nothing: the site it stands for is what is counted.
            cite.update(url=f"https://{site}/", site=site)
            if site_from_title(cite.get("title")):
                del cite["title"]
        if cite["url"] not in seen:  # one page is one source of an answer, however many times the answer points at it
            seen.add(cite["url"])
            out.append(cite)
    return out


def normalize(row: dict) -> dict:
    """One answer in the shape the scorer reads, whatever shape it was written in."""
    prompt_id = str(row.get("promptId") or row.get("promptText") or "")
    engine = engine_id(row.get("engine"))
    cohort = str(row.get("cohort") or "category").lower()
    if row.get("aboutYou"):
        cohort = "brand"
    text = str(row.get("text") or "").strip()
    status = str(row.get("status") or "").lower()
    if status not in ("error", "noanswer"):
        status = "answered" if text else "noanswer"
    out = dict(row)
    out.update(
        id=str(row.get("id") or f"{prompt_id}:{engine}"),
        promptId=prompt_id,
        promptText=str(row.get("promptText") or prompt_id),
        engine=engine,
        cohort=cohort,
        text=text,
        status=status,
        citations=_citations(row),
        labelled=any(row.get(key) is not None for key in LABEL_KEYS + ("stance",)),
    )
    return out


def load_snapshot(path: Any) -> dict:
    data = read_json(path)
    if isinstance(data, list):
        data = {"answers": data}
    return {
        "brand": str(data.get("brand") or ""),
        "domain": str(data.get("domain") or ""),
        "collectedAt": data.get("collectedAt") or data.get("checkedAt"),
        "facts": list(data.get("facts") or []),
        "answers": [normalize(row) for row in data.get("answers") or [] if isinstance(row, dict)],
        "raw": data,
    }


def apply_labels(answers: List[dict], labels: Any) -> int:
    """Lay a labels file over the answers. Labels: {answerId: {...}} or [{id, ...}]. Returns how many matched."""
    if isinstance(labels, dict) and "labels" in labels:
        labels = labels["labels"]
    if isinstance(labels, list):
        labels = {str(item.get("id")): item for item in labels if isinstance(item, dict) and item.get("id")}
    matched = 0
    by_id = {a["id"]: a for a in answers}
    for answer_id, label in (labels or {}).items():
        target = by_id.get(str(answer_id))
        if target is None or not isinstance(label, dict):
            continue
        # A key left empty (null) is a judgment nobody made yet: it changes nothing, so a template that was
        # written out and never filled in cannot turn into forty-eight answers that "name no business".
        given = [key for key in LABEL_KEYS + ("stance",) if label.get(key) is not None]
        for key in given:
            target[key] = label[key]
        if label.get("note"):
            target["note"] = label["note"]
        if given:
            target["labelled"] = True
            if label.get("readBy"):  # the model that read this answer, when a model did (`label`)
                target["readBy"] = str(label["readBy"])
            matched += 1
    return matched


def readers_sentence(score: dict) -> str:
    """One plain sentence on the answers a model read, or "" when a person or an agent read them all."""
    count, models = score["counts"].get("readByModel", 0), score.get("readers") or []
    if not count:
        return ""
    by = models[0] if len(models) == 1 else ", ".join(models[:-1]) + " and " + models[-1]
    return f"{count} of these answers {'was' if count == 1 else 'were'} read by a model ({by}), not by a person. Read a few yourself before acting on one."


def unsearched_sentence(score: dict) -> str:
    """One plain sentence on the answers given without a web search, or "" when there were none recorded."""
    rows = score.get("unsearched") or []
    if not rows:
        return ""
    parts = [f"{engine_label(r['engine'])} answered {r['unsearched']} of {r['answers']} without searching the web" for r in rows]
    listed = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    return f"{listed}. An answer given from memory cites no page, whoever it is about."


def _pct(part: int, whole: int) -> float:
    return round(part / whole * 100, 1) if whole else 0.0


def _mark(answer: dict, cited: bool, brand_prompt: bool) -> str:
    if answer["status"] != "answered":
        return answer["status"]  # noanswer | error
    if answer.get("otherBrandMixup"):
        return "mixup"
    if brand_prompt:
        if answer.get("wrongClaims"):
            return "wrong"
        if not answer["labelled"]:
            return "unlabelled"
        stance = str(answer.get("stance") or "").lower()
        return {"doubts": "doubts", "warns": "doubts", "vouches": "vouches"}.get(stance, "right")
    if answer.get("recommended"):
        return "recommended"
    if answer.get("proseNamed"):
        return "named"
    if cited:
        return "cited"
    return "absent" if answer["labelled"] else "unlabelled"


def score_answers(
    answers: List[dict],
    target_domain: str = "",
    prev_answers: Optional[List[dict]] = None,
    brand: str = "",
) -> dict:
    answers = [a if "labelled" in a else normalize(a) for a in answers]
    counts = Counter()
    cohorts: Dict[str, Counter] = defaultdict(Counter)
    cohort_prompts: Dict[str, set] = defaultdict(set)
    engines: Dict[str, Counter] = defaultdict(Counter)
    searches: Dict[str, Counter] = defaultdict(Counter)
    mixups: List[dict] = []
    fact_errors: List[dict] = []
    rivals_named: Counter = Counter()
    rivals_shown: Dict[str, str] = {}
    gap_pages: Dict[str, dict] = {}
    own_pages: Dict[str, dict] = {}
    board: Dict[str, dict] = {}
    prompt_vendors: Dict[str, int] = defaultdict(int)
    prompt_answered: Dict[str, int] = defaultdict(int)
    prompt_engines_silent: Dict[str, List[str]] = defaultdict(list)
    prompt_unrecorded: set = set()
    engines_seen: List[str] = []
    readers: List[str] = []

    for a in answers:
        engine = a["engine"]
        if engine not in engines_seen:
            engines_seen.append(engine)
        brand_prompt = a["cohort"] == "brand"
        domain = target_domain or str(a.get("targetDomain") or "")
        cite_urls = [c["url"] for c in a["citations"]]
        mixed_up = bool(a.get("otherBrandMixup"))
        cited = (not mixed_up) and (bool(a.get("cited")) or (bool(domain) and any(host_matches(u, domain) for u in cite_urls)))
        mark = _mark(a, cited, brand_prompt)

        row = board.setdefault(a["promptId"], {"promptId": a["promptId"], "text": a["promptText"], "cohort": a["cohort"], "cells": {}})
        row["cells"][engine] = {"mark": mark, "note": str(a.get("note") or ""), "id": a["id"]}

        if engine == "google_aio":
            counts["aioChecked"] += 1
            if a["status"] == "answered":
                counts["aioShown"] += 1
        if a["status"] == "error":
            counts["errors"] += 1
            continue
        if a["status"] != "answered":
            counts["noAnswer"] += 1
            continue  # an engine that showed no answer is not an engine that left the business out
        if not a["labelled"]:
            counts["unlabelled"] += 1
        elif a.get("readBy"):
            counts["readByModel"] += 1
            if a["readBy"] not in readers:
                readers.append(str(a["readBy"]))
        searches[engine]["answers"] += 1
        if a.get("searched") is False:  # recorded as such when collected; a missing field is not a "no"
            searches[engine]["unsearched"] += 1

        for wrong in a.get("wrongClaims") or []:
            if isinstance(wrong, dict):
                fact_errors.append({
                    "promptId": a["promptId"], "promptText": a["promptText"], "cohort": a["cohort"], "engine": engine,
                    "said": str(wrong.get("said") or ""), "fact": str(wrong.get("fact") or ""), "citations": cite_urls,
                })

        if mixed_up:
            mixups.append({"promptId": a["promptId"], "promptText": a["promptText"], "engine": engine, "otherBrand": str(a["otherBrandMixup"])})

        if brand_prompt:
            counts["brandAnswers"] += 1
            if a.get("wrongClaims"):
                counts["brandAnswersWrong"] += 1
            continue

        recommended = bool(a.get("recommended")) and not mixed_up
        named = (bool(a.get("proseNamed")) or recommended) and not mixed_up
        counts["buyerAnswers"] += 1
        prompt_answered[a["promptId"]] += 1
        cohort_prompts[a["cohort"]].add(a["promptId"])
        for bucket in (cohorts[a["cohort"]], engines[engine]):
            bucket["answers"] += 1
            bucket["cited"] += cited
            bucket["named"] += named
            bucket["recommended"] += recommended
        counts["cited"] += cited
        counts["named"] += named
        counts["recommended"] += recommended
        if (cited or named) and not recommended:
            counts["citedNotRecommended"] += 1

        rivals = [str(r).strip() for r in (a.get("rivals") or []) if str(r).strip()]
        for key in {r.lower() for r in rivals}:
            rivals_named[key] += 1
        for r in rivals:
            rivals_shown.setdefault(r.lower(), r)
        vendors = len(rivals) + int(recommended) + int(named) + int(mixed_up)
        # "No business named" is a reading someone recorded (`rivals: []`), never a guess from a missing field.
        recorded = isinstance(a.get("rivals"), list)
        if not recorded:
            prompt_unrecorded.add(a["promptId"])
        prompt_vendors[a["promptId"]] += vendors
        if not vendors and recorded:
            counts["vendorlessAnswers"] += 1
            prompt_engines_silent[a["promptId"]].append(engine)

        for c in a["citations"]:
            url = c["url"]
            mine = bool(domain) and host_matches(url, domain)
            if recommended or (mine and mixed_up):
                continue
            book = own_pages if mine else gap_pages
            entry = book.setdefault(url, {"url": url, "domain": normalize_host(url), "title": c.get("title", ""), "kind": c.get("kind") or address_kind(url) or "page", "answers": 0, "engines": [], "prompts": []})
            entry["answers"] += 1
            if not entry["title"] and c.get("title"):
                entry["title"] = c["title"]
            if engine not in entry["engines"]:
                entry["engines"].append(engine)
            if a["promptText"] not in entry["prompts"]:
                entry["prompts"].append(a["promptText"])

    vendorless = [board[pid]["text"] for pid, n in prompt_answered.items() if n and prompt_vendors[pid] == 0 and pid not in prompt_unrecorded]

    engines_order = [e for e in ENGINE_ORDER if e in engines_seen] + [e for e in engines_seen if e not in ENGINE_ORDER]
    board_rows = sorted(board.values(), key=lambda r: (COHORT_ORDER.index(r["cohort"]) if r["cohort"] in COHORT_ORDER else 9))
    buyer = counts["buyerAnswers"]

    gap_list = sorted(gap_pages.values(), key=lambda p: (-p["answers"], -len(p["engines"]), p["url"]))
    domains: Dict[str, dict] = {}
    for p in gap_list:
        d = domains.setdefault(p["domain"], {"domain": p["domain"], "answers": 0, "pages": 0})
        d["answers"] += p["answers"]
        d["pages"] += 1
    own_list = sorted(own_pages.values(), key=lambda p: (-p["answers"], p["url"]))

    voice = [{"brand": rivals_shown[key], "answers": n, "you": False} for key, n in rivals_named.items()]
    if brand or target_domain:
        voice.append({"brand": brand or target_domain, "answers": counts["named"], "you": True})
    # Most named first; on a tie the business itself, then by name, so two runs on the same answers list them alike.
    voice.sort(key=lambda v: (-v["answers"], not v["you"], v["brand"].lower()))

    result: Dict[str, Any] = {
        "brand": brand,
        "domain": target_domain,
        "engines": engines_order,
        "counts": {
            "buyerQuestions": len(prompt_answered),
            "buyerAnswers": buyer,
            "cited": counts["cited"],
            "named": counts["named"],
            "recommended": counts["recommended"],
            "citedNotRecommended": counts["citedNotRecommended"],
            "vendorlessAnswers": counts["vendorlessAnswers"],
            "vendorlessQuestions": len(vendorless),
            "brandAnswers": counts["brandAnswers"],
            "brandAnswersWrong": counts["brandAnswersWrong"],
            "factErrors": len(fact_errors),
            "aioChecked": counts["aioChecked"],
            "aioShown": counts["aioShown"],
            "noAnswer": counts["noAnswer"],
            "errors": counts["errors"],
            "unlabelled": counts["unlabelled"],
            "readByModel": counts["readByModel"],
        },
        "readers": sorted(readers),
        "rates": {
            "citedPct": _pct(counts["cited"], buyer),
            "namedPct": _pct(counts["named"], buyer),
            "recommendedPct": _pct(counts["recommended"], buyer),
            "aioTriggerPct": _pct(counts["aioShown"], counts["aioChecked"]) if counts["aioChecked"] else None,
        },
        "cohorts": [
            {"cohort": k, "questions": len(cohort_prompts[k]), "answers": v["answers"], "cited": v["cited"], "named": v["named"], "recommended": v["recommended"]}
            for k, v in sorted(cohorts.items(), key=lambda kv: COHORT_ORDER.index(kv[0]) if kv[0] in COHORT_ORDER else 9)
        ],
        "byEngine": [
            {"engine": e, "answers": engines[e]["answers"], "cited": engines[e]["cited"], "named": engines[e]["named"], "recommended": engines[e]["recommended"]}
            for e in engines_order if engines[e]["answers"]
        ],
        # Answers an engine gave without searching the web, where the collector recorded it. Such an answer cites no page.
        "unsearched": [{"engine": e, "answers": searches[e]["answers"], "unsearched": searches[e]["unsearched"]} for e in engines_order if searches[e]["unsearched"]],
        "board": board_rows,
        "vendorlessPrompts": sorted(vendorless),
        "mixups": mixups,
        "factErrors": fact_errors,
        "shareOfVoice": voice,
        "topCitedPages": gap_list,
        "topCitedDomains": sorted(domains.values(), key=lambda d: (-d["answers"], d["domain"])),
        "ownPagesCited": own_list,
    }
    result["actions"] = _actions(result, prompt_engines_silent, board)

    if prev_answers is not None:
        result["diff"] = _diff(answers, [a if "labelled" in a else normalize(a) for a in prev_answers], target_domain, brand)
    return result


def _actions(result: dict, silent: Dict[str, List[str]], board: Dict[str, dict]) -> List[dict]:
    """The work the answers point to, most direct first."""
    c = result["counts"]
    vacancies = [{"prompt": board[pid]["text"], "engines": engines} for pid, engines in silent.items() if board[pid]["text"] in result["vendorlessPrompts"]]
    upgrades = result["ownPagesCited"]
    return [
        {
            "kind": "fact", "count": c["factErrors"],
            "title": "Correct what assistants get wrong about you",
            "how": "Find where each wrong claim comes from (the page the answer cites, or a page of yours that never states the fact) and fix the words there. State the true fact in plain text on your own pricing, about and FAQ pages.",
            "items": result["factErrors"],
        },
        {
            "kind": "mixup", "count": len(result["mixups"]),
            "title": "Stop being mistaken for another business",
            "how": "Say who you are in the first sentence of the homepage and the about page (name, what you do, where), and link your official profiles with sameAs.",
            "items": result["mixups"],
        },
        {
            "kind": "page", "count": c["citedNotRecommended"],
            "title": "Strengthen the pages assistants already read",
            "how": "These answers read your site or named you, then recommended someone else. Edit those same pages: who it is for, the price, proof, how it compares. Do not publish a second page on the topic.",
            "items": upgrades,
        },
        {
            "kind": "vacancy", "count": c["vendorlessQuestions"],
            "title": "Answer the questions nobody owns yet",
            "how": "No assistant named any business for these. One page that answers the question directly, with real numbers, has an open path to being the source.",
            "items": vacancies,
        },
        {
            "kind": "gap", "count": len(result["topCitedPages"]),
            "title": "Get onto the pages assistants cite instead of you",
            "how": "These pages were cited in answers that left you out. Work down from the ones cited most: ask the list's keeper to add you, answer the thread as yourself and say who you are, pitch the publication.",
            "items": result["topCitedPages"],
        },
    ]


def _diff(now: List[dict], before: List[dict], domain: str, brand: str) -> dict:
    def buyer_ids(rows: List[dict]) -> set:
        return {a["promptId"] for a in rows if a["cohort"] != "brand"}

    shared = buyer_ids(now) & buyer_ids(before)
    cur = score_answers([a for a in now if a["promptId"] in shared], target_domain=domain, brand=brand)
    old = score_answers([a for a in before if a["promptId"] in shared], target_domain=domain, brand=brand)
    old_cells = {(r["promptId"], e): cell["mark"] for r in old["board"] for e, cell in r["cells"].items()}
    rank = {"recommended": 3, "named": 2, "cited": 1, "absent": 0}
    moves = []
    for r in cur["board"]:
        for e, cell in r["cells"].items():
            was = old_cells.get((r["promptId"], e))
            if was in rank and cell["mark"] in rank and was != cell["mark"]:
                moves.append({"prompt": r["text"], "engine": e, "was": was, "now": cell["mark"], "better": rank[cell["mark"]] > rank[was]})
    old_errors = {(f["engine"], f["promptId"], f["said"]) for f in score_answers(before, target_domain=domain, brand=brand)["factErrors"]}
    new_errors = {(f["engine"], f["promptId"], f["said"]) for f in score_answers(now, target_domain=domain, brand=brand)["factErrors"]}
    return {
        "sharedBuyerQuestions": len(shared),
        "citedDelta": cur["counts"]["cited"] - old["counts"]["cited"],
        "namedDelta": cur["counts"]["named"] - old["counts"]["named"],
        "recommendedDelta": cur["counts"]["recommended"] - old["counts"]["recommended"],
        "recommendedPctDelta": round(cur["rates"]["recommendedPct"] - old["rates"]["recommendedPct"], 1),
        "moves": moves,
        "factErrorsFixed": len(old_errors - new_errors),
        "factErrorsNew": len(new_errors - old_errors),
    }
