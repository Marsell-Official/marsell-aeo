"""Ask the answer engines a fixed set of questions, with each engine's own web search on, and keep what they say.

One key reaches all four: OpenRouter (https://openrouter.ai). Its web plugin with the "native" engine runs
OpenAI's, Anthropic's and Google's own search for their models, and Perplexity's Sonar searches by itself.
The citations are the answer's url_citation annotations. Every call is paid for by the key's owner, so the
plan is shown first and nothing is sent without a yes.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import REPO_URL, __version__, net, read_json
from .score import engine_id, engine_label

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"

# The model each engine is asked on, as OpenRouter names it. A person can change any of them with
# --model chatgpt=<id> or the AEO_MODEL_CHATGPT environment variable; `web` says whether the web plugin is needed.
ENGINES: Dict[str, Dict[str, Any]] = {
    "chatgpt": {"model": "openai/gpt-6-luna", "web": True},
    "claude": {"model": "anthropic/claude-sonnet-5.5", "web": True},
    "gemini": {"model": "google/gemini-3.8-flash", "web": True},
    "perplexity": {"model": "perplexity/sonar", "web": False},
}

# An answer with its own web search runs long. Two minutes covers the body; past it the call is a timeout.
ANSWER_SECONDS = 120.0
# Statuses worth one more try: a timeout or a busy upstream. A refused key or an empty balance is not.
PASSING_TROUBLE = (408, 429, 500, 502, 503, 504)


class AskError(Exception):
    pass


def model_for(engine: str, overrides: Optional[Dict[str, str]] = None) -> str:
    overrides = overrides or {}
    return overrides.get(engine) or os.environ.get(f"AEO_MODEL_{engine.upper()}") or ENGINES[engine]["model"]


def load_prompts(path: Any) -> dict:
    data = read_json(path)
    if isinstance(data, list):
        data = {"prompts": data}
    prompts = []
    for index, item in enumerate(data.get("prompts") or [], start=1):
        if isinstance(item, str):
            item = {"text": item}
        text = str(item.get("text") or item.get("promptText") or "").strip()
        if not text:
            continue
        prompts.append({"id": str(item.get("id") or f"p{index}"), "text": text, "cohort": str(item.get("cohort") or "category").lower()})
    if not prompts:
        raise AskError("The prompts file holds no questions. It needs {\"prompts\": [{\"id\", \"text\", \"cohort\"}]}.")
    return {"brand": str(data.get("brand") or ""), "domain": str(data.get("domain") or ""), "facts": list(data.get("facts") or []), "prompts": prompts}


def read_answer(body: dict) -> dict:
    """The text, the cited pages, the model that served it and what it cost, from an OpenRouter chat completion."""
    choices = body.get("choices") or []
    message = (choices[0].get("message") if choices and isinstance(choices[0], dict) else None) or {}
    content = message.get("content")
    if isinstance(content, list):
        content = "".join(str(part.get("text") or "") for part in content if isinstance(part, dict))
    text = str(content or "").strip()
    citations: List[dict] = []
    seen = set()
    for note in message.get("annotations") or []:
        cite = note.get("url_citation") if isinstance(note, dict) and note.get("type") == "url_citation" else None
        if isinstance(cite, dict) and cite.get("url") and cite["url"] not in seen:
            seen.add(cite["url"])
            citations.append({"url": cite["url"], **({"title": cite["title"]} if cite.get("title") else {})})
    for url in body.get("citations") or []:  # Perplexity's own list, when the annotations do not carry it
        if isinstance(url, str) and url not in seen:
            seen.add(url)
            citations.append({"url": url})
    usage = body.get("usage") or {}
    cost = usage.get("cost")
    return {
        "text": text,
        "citations": citations,
        "model": str(body.get("model") or ""),
        "costUsd": float(cost) if isinstance(cost, (int, float)) else None,
    }


def _post(url: str, key: str, payload: dict, timeout: float) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
            "HTTP-Referer": REPO_URL,
            "X-Title": "marsell-aeo",
            "User-Agent": f"marsell-aeo/{__version__}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=net._context()) as response:
            return {"status": response.status, "body": json.loads(response.read().decode("utf-8", errors="replace"))}
    except urllib.error.HTTPError as err:
        said = ""
        try:
            said = (json.loads(err.read().decode("utf-8", errors="replace")).get("error") or {}).get("message") or ""
        except Exception:
            pass
        return {"status": err.code, "error": said or f"HTTP {err.code}"}
    except Exception as err:
        timed_out = "timed out" in str(err).lower()
        return {"status": 408 if timed_out else 0, "error": "no answer within two minutes" if timed_out else str(getattr(err, "reason", err))}


def ask_one(prompt: dict, engine: str, model: str, key: str, base_url: str = DEFAULT_BASE_URL, timeout: float = ANSWER_SECONDS) -> dict:
    payload: Dict[str, Any] = {"model": model, "messages": [{"role": "user", "content": prompt["text"]}], "usage": {"include": True}}
    if ENGINES.get(engine, {}).get("web", True):
        # The request shape Marsell's own weekly checks send. With the native engine the model's maker runs the search.
        payload["plugins"] = [{"id": "web", "engine": "native", "max_results": 5}]
    row = {
        "id": f"{prompt['id']}:{engine}",
        "promptId": prompt["id"],
        "promptText": prompt["text"],
        "cohort": prompt["cohort"],
        "engine": engine,
        "model": model,
        "surface": "api",
        "searched": True,
        "checkedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    got = _post(f"{base_url.rstrip('/')}/chat/completions", key, payload, timeout)
    if got["status"] in PASSING_TROUBLE:
        time.sleep(2)
        got = _post(f"{base_url.rstrip('/')}/chat/completions", key, payload, timeout)
    if got["status"] != 200:
        row.update(status="error", error=f"{got['status']}: {got.get('error') or 'refused'}", text="", citations=[])
        return row
    answer = read_answer(got["body"])
    row.update(
        status="answered" if answer["text"] else "noanswer",
        text=answer["text"],
        citations=answer["citations"],
        model=answer["model"] or model,
        costUsd=answer["costUsd"],
    )
    return row


def plan(prompts: List[dict], engines: List[str], done: set) -> List[tuple]:
    return [(p, e) for p in prompts for e in engines if (p["id"], e) not in done]


def run(
    prompts_file: dict,
    engines: List[str],
    key: str,
    out_path: Path,
    overrides: Optional[Dict[str, str]] = None,
    base_url: str = DEFAULT_BASE_URL,
    parallel: int = 4,
    fresh: bool = False,
    on_answer: Optional[Callable[[dict, int, int], None]] = None,
) -> dict:
    """Ask every question of every engine, writing the file as answers arrive so a stopped run loses nothing."""
    snapshot: Dict[str, Any] = {"brand": prompts_file["brand"], "domain": prompts_file["domain"], "facts": prompts_file["facts"], "answers": []}
    if out_path.exists() and not fresh:
        try:
            kept = read_json(out_path)
            snapshot["answers"] = [a for a in kept.get("answers", []) if a.get("status") != "error"]
        except (ValueError, OSError):
            pass
    done = {(a.get("promptId"), engine_id(a.get("engine"))) for a in snapshot["answers"]}
    todo = plan(prompts_file["prompts"], engines, done)
    total = len(todo)
    finished = 0

    def save() -> None:
        snapshot["collectedAt"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        snapshot["tool"] = {"name": "marsell-aeo", "version": __version__}
        out_path.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def one(job: tuple) -> dict:
        prompt, engine = job
        return ask_one(prompt, engine, model_for(engine, overrides), key, base_url=base_url)

    # A few at a time: enough to finish in minutes, few enough that one key's rate limit is not the story.
    for start in range(0, total, max(1, parallel)):
        for row in net.together(todo[start:start + max(1, parallel)], one, workers=parallel):
            snapshot["answers"].append(row)
            finished += 1
            if on_answer:
                on_answer(row, finished, total)
        save()
    if not todo:
        save()
    costs = [a.get("costUsd") for a in snapshot["answers"] if isinstance(a.get("costUsd"), (int, float))]
    return {
        "asked": total,
        "answered": sum(1 for a in snapshot["answers"] if a.get("status") == "answered"),
        "errors": [a for a in snapshot["answers"] if a.get("status") == "error"],
        "costUsd": round(sum(costs), 4) if costs else None,
        "answers": len(snapshot["answers"]),
    }


def describe_plan(prompts: List[dict], engines: List[str], overrides: Optional[Dict[str, str]] = None, already: int = 0) -> str:
    calls = len(prompts) * len(engines) - already
    lines = [f"{len(prompts)} questions x {len(engines)} engines = {len(prompts) * len(engines)} answers" + (f" ({already} already collected, {calls} to ask)" if already else "") + "."]
    for engine in engines:
        lines.append(f"  {engine_label(engine):<11} {model_for(engine, overrides)}")
    lines.append("Each is one paid call on your OpenRouter key, with web search on. OpenRouter reports the cost of each; the total is printed at the end.")
    return "\n".join(lines)
