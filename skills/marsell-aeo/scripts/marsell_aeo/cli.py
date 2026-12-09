"""The command line: check a site, ask the engines, read and score their answers, write the report."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from . import REPO_URL, __version__, read_json, ask as asking, badge as badges, bots as botlist, changes, compare as comparing, github, llms as llmstxt, net, reader
from . import report_html, report_text, score as scoring, sitecheck, track as tracking

EPILOG = f"""
examples:
  marsell-aeo check https://example.com                     what AI crawlers can reach and read
  marsell-aeo check https://example.com --html report.html  the same, as a page to share
  marsell-aeo check https://example.com --fail-on high      for CI: exit 1 on a high or critical problem
  marsell-aeo compare you.com rival.com other.com --html compare.html   your site beside your rivals
  marsell-aeo track https://example.com --dir aeo           this week's run, kept in a folder with what moved
  marsell-aeo ask prompts.json -o answers.json              ask ChatGPT, Claude, Gemini and Perplexity
  marsell-aeo read answers.json --unlabelled                print the answers still to be read
  marsell-aeo score answers.json --labels labels.json       cited, named, recommended, and what to do
  marsell-aeo report --site https://example.com --answers answers.json -o report.html
  marsell-aeo llms https://example.com -o llms.txt          a starting llms.txt from the sitemap

docs: {REPO_URL}
"""

# Sites checked at the same moment by `compare`. Each check already holds up to eight connections of its own.
SITES_AT_ONCE = 4

# The exit status when --public-only refuses the site it was given. 1 is --fail-on's and 2 is a mistyped command's.
REFUSED = 3
PUBLIC_ONLY_HELP = (
    "for a server that checks sites strangers name: open only addresses on the public internet, on ports 80 and 443, "
    "each hop of a redirect included; read no saved check from a file; use no proxy. A site that is refused exits 3. "
    "MARSELL_AEO_PUBLIC_ONLY=1 in the environment does the same"
)


def _out(text: str) -> None:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")


def _err(text: str) -> None:
    sys.stderr.write(text + "\n")


def _write(path: str, text: str) -> None:
    target = Path(path)
    if target.parent and not target.parent.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    _err(f"wrote {target}")


def _format(args) -> str:
    if args.format:
        return args.format
    return "term" if sys.stdout.isatty() else "md"


def _emit(args, renderers: dict) -> None:
    """Print in the chosen format, and write any of --html, --json, --md that were asked for."""
    for flag in ("html", "json", "md"):
        path = getattr(args, flag, None)
        if path:
            _write(path, renderers[flag]())
    chosen = _format(args)
    if getattr(args, "output", None):
        _write(args.output, renderers[chosen]())
    elif not (getattr(args, "quiet", False)):
        _out(renderers[chosen]())


def _add_output(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--format", choices=("term", "md", "json", "html"), help="what to print: term (colour, the default in a terminal), md (the default when piped), json or html")
    parser.add_argument("-o", "--output", help="write the printed format to this file instead of the screen")
    parser.add_argument("--html", metavar="FILE", help="also write the report as a self-contained HTML page")
    parser.add_argument("--json", metavar="FILE", help="also write the full report as JSON")
    parser.add_argument("--md", metavar="FILE", help="also write the report as markdown")
    parser.add_argument("-q", "--quiet", action="store_true", help="print nothing; write only the files asked for")


# ----------------------------------------------------------------------------- check


def _site(source: str, args=None) -> dict:
    """A crawl check: read from a file saved by `check --json`, or made now of an address. With --public-only the
    source came from a stranger, so it is only ever an address: no file on this computer is read for it."""
    if not net.is_public_only() and Path(source).is_file():
        site = read_json(source)
    else:
        refused = net.refusal(source) if net.is_public_only() else None
        if refused:
            raise net.Refused(refused)
        site = sitecheck.audit_site(
            source, extra_pages=getattr(args, "page", None), archetype=getattr(args, "archetype", None), timeout=getattr(args, "timeout", 15.0),
            max_sitemaps=getattr(args, "max_sitemaps", 10), probe=not getattr(args, "no_probe", False),
        )
    return sitecheck.leave_out(site, changes.ids(getattr(args, "ignore", None) or []))


def _confirm(question: str, yes: bool) -> bool:
    """A yes before anything paid is sent: the flag, or the person at the keyboard. Nobody there means no."""
    if yes:
        return True
    if not sys.stdin.isatty():
        _err("\nNothing was sent. Add --yes to go ahead.")
        return False
    sys.stderr.write(f"\n{question} [y/N] ")
    sys.stderr.flush()
    if sys.stdin.readline().strip().lower() in ("y", "yes"):
        return True
    _err("Nothing was sent.")
    return False


def cmd_check(args) -> int:
    site = _site(args.url, args)
    _emit(args, {
        "term": lambda: report_text.site_terminal(site, verbose=args.verbose),
        "md": lambda: report_text.site_markdown(site),
        "json": lambda: json.dumps(site, indent=2, ensure_ascii=False),
        "html": lambda: report_html.render(site=site),
    })
    if args.fail_on and sitecheck.worst_at_or_above(site, args.fail_on):
        _err(f"failing: a problem at {args.fail_on} or above was found.")
        return 1
    return 0


# ----------------------------------------------------------------------------- ask


def cmd_ask(args) -> int:
    try:
        prompts_file = asking.load_prompts(args.prompts)
    except (OSError, ValueError, asking.AskError) as err:
        _err(f"Could not read {args.prompts}: {err}")
        return 2
    chosen = _engines(args)
    if chosen is None:
        return 2
    engines, overrides = chosen
    out_path = Path(args.output)
    done = set()
    if out_path.exists() and not args.fresh:
        try:
            kept = read_json(out_path)
            done ={(a.get("promptId"), scoring.engine_id(a.get("engine"))) for a in kept.get("answers", []) if a.get("status") != "error"}
        except (ValueError, OSError):
            done = set()
    todo = asking.plan(prompts_file["prompts"], engines, done)
    _err(asking.describe_plan(prompts_file["prompts"], engines, overrides, already=len(prompts_file["prompts"]) * len(engines) - len(todo)))
    if args.dry_run:
        return 0
    if not todo:
        _err(f"Nothing left to ask. {out_path} already holds every answer; add --fresh to ask again.")
        return 0
    key = os.environ.get(args.key_env, "").strip()
    if not key:
        _err(
            f"\nNo key found in ${args.key_env}. One OpenRouter key reaches all four engines: https://openrouter.ai/keys\n"
            "Without a key, collect answers by hand or with your own agent's web search, in the same JSON shape.\n"
            f"See {REPO_URL}#collect-the-answers"
        )
        return 2
    if not _confirm(f"Ask these {len(todo)} now?", args.yes):
        return 0
    result = asking.run(prompts_file, engines, key, out_path, overrides=overrides, base_url=args.base_url, parallel=args.parallel, fresh=args.fresh, on_answer=_asked)
    _ask_summary(result, out_path)
    _err(f"Next: read them (marsell-aeo read {out_path} --unlabelled), label what each says, then score.")
    return 0


def _asked(row: dict, finished: int, total: int) -> None:
    state = "answered" if row["status"] == "answered" else row.get("error") or row["status"]
    cites = ""
    if row["status"] == "answered":
        sources = len(row.get("citations") or [])
        cites = ", no web search" if row.get("searched") is False else f", {sources} {'source' if sources == 1 else 'sources'}"
    _err(f"  [{finished}/{total}] {scoring.engine_label(row['engine']):<11} {row['promptText'][:60]:<60} {state}{cites}")


def _ask_summary(result: dict, out_path: Path) -> None:
    if result["costUsd"] is None:
        cost = " OpenRouter reported no cost; see your usage page there."
    else:
        cost = f" They cost ${result['costUsd']:.4f}, as OpenRouter reports it"
        cost += f", not counting {result['unpriced']} that came with no price." if result["unpriced"] else "."
        if result["ownKey"]:
            cost += f" {result['ownKey']} ran on your own provider key: that part is billed by the provider, and is in the total."
    _err(f"\n{result['answered']} of {result['answers']} answers collected in {out_path}.{cost}")
    if result["unsearched"]:
        _err(f"{result['unsearched']} of them came without a web search (no sources, and no search reported), so they cite no page.")
    if result["errors"]:
        _err(f"{len(result['errors'])} calls failed. Run the same command again to ask only those.")


def _engines(args) -> Optional[tuple]:
    """(the engines to ask, the model each is asked on when it is not the usual one), or None when one is unknown."""
    engines = [scoring.engine_id(e) for e in (args.engines.split(",") if args.engines else asking.ENGINES)]
    unknown = [e for e in engines if e not in asking.ENGINES]
    if unknown:
        _err(f"Unknown engine: {', '.join(unknown)}. Choose from {', '.join(asking.ENGINES)}.")
        return None
    overrides = {}
    for pair in args.model or []:
        name, _, model = pair.partition("=")
        overrides[scoring.engine_id(name)] = model.strip()
    return engines, overrides


# ----------------------------------------------------------------------------- label


def _read_summary(result: dict, labels_path: Path) -> None:
    if result["costUsd"] is None:
        cost = " OpenRouter reported no cost; see your usage page there."
    else:
        cost = f" The readings cost ${result['costUsd']:.4f}, as OpenRouter reports it" + (f", not counting {result['unpriced']} that came with no price." if result["unpriced"] else ".")
    _err(f"\n{result['read']} of {result['asked']} answers read by {result['model']}, in {labels_path}.{cost}")
    if result["failed"]:
        _err(f"{len(result['failed'])} could not be read ({result['failed'][0]['error']}). They stay unread; run the same command again to read only those.")


def cmd_label(args) -> int:
    try:
        snapshot = scoring.load_snapshot(args.answers)
    except (OSError, ValueError) as err:
        _err(f"Could not read the answers: {err}")
        return 2
    labels_path = Path(args.output)
    if labels_path.exists():
        scoring.apply_labels(snapshot["answers"], read_json(labels_path))
    todo = reader.waiting(snapshot["answers"])
    model = reader.reader_model(args.reader)
    if not todo:
        _err("Nothing left to read: every answer has its labels.")
        return 0
    _err(reader.describe_plan(len(todo), model))
    if args.dry_run:
        return 0
    key = os.environ.get(args.key_env, "").strip()
    if not key:
        _err(f"\nNo key found in ${args.key_env}. The reading runs on your OpenRouter key: https://openrouter.ai/keys\nWithout one, read the answers yourself or with your agent: marsell-aeo read {args.answers} --unlabelled")
        return 2
    if not _confirm(f"Read these {len(todo)} now?", args.yes):
        return 0
    result = reader.run(
        snapshot["answers"], snapshot["brand"], snapshot["domain"], snapshot["facts"], labels_path, key, model,
        base_url=args.base_url, parallel=args.parallel, on_read=lambda a, got, done, total: _err(reader.progress_line(a, got, done, total)),
    )
    _read_summary(result, labels_path)
    _err(f"Next: marsell-aeo score {args.answers} --labels {labels_path}")
    return 0


# ----------------------------------------------------------------------------- read


def cmd_read(args) -> int:
    snapshot = scoring.load_snapshot(args.answers)
    if args.labels:
        scoring.apply_labels(snapshot["answers"], read_json(args.labels))
    brand, domain = snapshot["brand"], snapshot["domain"]
    rows = [a for a in snapshot["answers"] if a["status"] == "answered"]
    if args.engine:
        rows = [a for a in rows if a["engine"] == scoring.engine_id(args.engine)]
    if args.prompt:
        rows = [a for a in rows if a["promptId"] == args.prompt]
    if args.unlabelled:
        rows = [a for a in rows if not a["labelled"]]
    if args.template:
        # Every judgment starts empty (null): an answer nobody read stays unread when the file is scored.
        skeleton = {}
        for a in rows:
            entry: dict = {"prompt": a["promptText"], "engine": a["engine"], "recommended": None, "proseNamed": None, "rivals": None, "otherBrandMixup": None, "wrongClaims": None}
            if a["cohort"] == "brand":
                entry["stance"] = None
            entry["note"] = ""
            skeleton[a["id"]] = entry
        text = json.dumps({"labels": skeleton}, indent=2, ensure_ascii=False)
        _write(args.output, text) if args.output else _out(text)
        return 0
    out = [f"# {len(rows)} answers to read" + (f" about {brand} ({domain})" if brand else ""), ""]
    if snapshot["facts"]:
        out += ["Confirmed facts to check each answer against:", ""] + [f"- {fact}" for fact in snapshot["facts"]] + [""]
    for a in rows:
        cites = [c["url"] for c in a["citations"]]
        cited = bool(domain) and any(scoring.host_matches(u, domain) for u in cites)
        written = bool(brand) and brand.lower() in a["text"].lower()
        out += [
            f"## {a['id']}",
            "",
            f"- engine: {scoring.engine_label(a['engine'])}" + (f" ({a.get('model')})" if a.get("model") else ""),
            f"- kind of question: {a['cohort']}",
            f"- question: {a['promptText']}",
            f"- links {domain or 'your domain'}: {'yes' if cited else 'no'}" + (f"; the letters \"{brand}\" appear in the text: {'yes' if written else 'no'} (a hint, not a verdict)" if brand else ""),
            "",
            a["text"],
            "",
        ]
        if cites:
            out += ["Sources:"] + [f"- {u}" for u in cites] + [""]
    _write(args.output, "\n".join(out) + "\n") if args.output else _out("\n".join(out))
    return 0


# ----------------------------------------------------------------------------- score


def _load_scored(answers_path: str, labels_path: Optional[str], prev_path: Optional[str], domain: str, merge: bool = False) -> dict:
    snapshot = scoring.load_snapshot(answers_path)
    if labels_path:
        matched = scoring.apply_labels(snapshot["answers"], read_json(labels_path))
        _err(f"{matched} labels laid over {len(snapshot['answers'])} answers.")
        if merge:
            raw = snapshot["raw"]
            by_id = {a["id"]: a for a in snapshot["answers"]}
            for row in raw.get("answers", []):
                source = by_id.get(str(row.get("id") or f"{row.get('promptId')}:{scoring.engine_id(row.get('engine'))}"))
                if source:
                    for key in scoring.LABEL_KEYS + ("stance", "note"):
                        if key in source:
                            row[key] = source[key]
            Path(answers_path).write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            _err(f"labels written into {answers_path}")
    prev = scoring.load_snapshot(prev_path)["answers"] if prev_path else None
    result = scoring.score_answers(snapshot["answers"], target_domain=domain or snapshot["domain"], prev_answers=prev, brand=snapshot["brand"])
    result["collectedAt"] = snapshot["collectedAt"]
    return result


def cmd_score(args) -> int:
    try:
        result = _load_scored(args.answers, args.labels, args.prev, args.domain, merge=args.merge)
    except (OSError, ValueError) as err:
        _err(f"Could not read the answers: {err}")
        return 2
    _emit(args, {
        "term": lambda: report_text.score_terminal(result),
        "md": lambda: report_text.score_markdown(result),
        "json": lambda: json.dumps(result, indent=2, ensure_ascii=False),
        "html": lambda: report_html.render(score=result, date=result.get("collectedAt")),
    })
    return 0


# ----------------------------------------------------------------------------- report


def cmd_report(args) -> int:
    site = None
    if args.site:
        site = _site(args.site, args)
    result = _load_scored(args.answers, args.labels, args.prev, args.domain) if args.answers else None
    if not site and not result:
        _err("Give --site (an address or a saved check) or --answers (a saved answers file), or both.")
        return 2
    _write(args.output, report_html.render(site=site, score=result, title=args.title or "", date=(result or {}).get("collectedAt"), theme=args.theme, credit=not args.no_credit))
    if result and not args.quiet:
        _out(report_text.score_terminal(result) if sys.stdout.isatty() else report_text.score_markdown(result))
    if site and not args.quiet:
        _out(report_text.site_terminal(site) if sys.stdout.isatty() else report_text.site_markdown(site))
    return 0


# ----------------------------------------------------------------------------- llms, bots


def cmd_llms(args) -> int:
    refused = net.refusal(args.url) if net.is_public_only() else None
    if refused:
        raise net.Refused(refused)
    text, made_from = llmstxt.generate(args.url, max_pages=args.max_pages, timeout=args.timeout)
    if args.output:
        _write(args.output, text)
    else:
        _out(text)
    _err(f"Listed {made_from['pagesListed']} of {made_from['pagesInSitemap']} pages ({made_from['pagesRead']} read; raise --max-pages for more). Read it through before publishing: it is a starting draft.")
    return 0


def cmd_bots(args) -> int:
    if args.robots:
        lines = ["# AI crawlers that decide whether you appear in answers: allowed."]
        for bot in botlist.BOTS:
            if botlist.reaches_answers(bot):
                lines += [f"User-agent: {bot.token}", "Allow: /", ""]
        lines += ["# AI training crawlers: your choice. Uncomment to keep your pages out of model training."]
        for bot in botlist.by_role("training"):
            lines += [f"# User-agent: {bot.token}", "# Disallow: /", "#"]
        _out("\n".join(lines).rstrip("#\n") + "\n")
        return 0
    if args.format == "json":
        _out(json.dumps([{"token": b.token, "maker": b.maker, "role": b.role, "powers": b.powers, "docs": b.docs, "note": b.note} for b in botlist.BOTS], indent=2))
        return 0
    out = ["| Crawler | Maker | Role | Used for | Maker's page |", "|---|---|---|---|---|"]
    for bot in botlist.BOTS:
        out.append(f"| `{bot.token}` | {bot.maker} | {botlist.ROLE_LABEL[bot.role]} | {bot.powers} | {bot.docs} |")
    _out("\n".join(out))
    return 0


# ----------------------------------------------------------------------------- diff, badge, comment


def cmd_diff(args) -> int:
    try:
        before, after = _site(args.before, args), _site(args.after, args)
    except (OSError, ValueError) as err:
        _err(f"Could not read the checks: {err}")
        return 2
    diff = changes.compare(before, after)
    text = json.dumps(diff, indent=2, ensure_ascii=False) if args.format == "json" else changes.markdown(diff, title=f"What changed on {comparing.site_name(after)}")
    _write(args.output, text) if args.output else _out(text)
    if args.fail_on and changes.broke_at(diff, args.fail_on):
        _err(f"failing: a new problem at {args.fail_on} or above.")
        return 1
    return 0


def cmd_badge(args) -> int:
    try:
        site = _site(args.site, args)
    except (OSError, ValueError) as err:
        _err(f"Could not read the check: {err}")
        return 2
    said = badges.state(site)
    _write(args.output, badges.svg(site))
    if args.endpoint:
        _write(args.endpoint, json.dumps(badges.endpoint(site), indent=2) + "\n")
    alt = f"{said['label']}: {said['message']}"
    _err(f"\n{alt}.\nIn a README:    [![{alt}]({args.output})]({REPO_URL})\nOn a web page:  <a href=\"{REPO_URL}\"><img src=\"/{Path(args.output).name}\" alt=\"{alt}\" height=\"20\"></a>")
    return 0


def cmd_comment(args) -> int:
    """Never fails the job: the check itself decides that. A comment that cannot be posted is said, and the run goes on."""
    try:
        site = sitecheck.leave_out(read_json(args.report), changes.ids(args.ignore or []))
        base = sitecheck.leave_out(read_json(args.base), changes.ids(args.ignore or [])) if args.base else None
    except (OSError, ValueError) as err:
        _err(f"Could not read the check: {err}")
        return 2
    text = github.body(site, base, args.at)
    if args.dry_run:
        _out(text or "Nothing to report, so no comment would be posted.")
        return 0
    repo, number = github.pull_request()
    repo, number = args.repo or repo, args.pr or number
    if not (repo and number):
        _err("This run is not for a pull request, so there is nowhere to comment.")
        return 0
    token = os.environ.get(args.token_env, "").strip()
    if not token:
        _err(f"No token in ${args.token_env}, so no comment was posted.")
        return 0
    try:
        _err(github.post(text, github.resolved(site, base), repo, number, token, api=os.environ.get("GITHUB_API_URL") or github.DEFAULT_API))
    except github.GitHubError as err:
        if err.status in (401, 403, 404):
            _err(f"GitHub would not let this run comment on the pull request ({err}). A pull request from a fork gets a read-only token. Otherwise give the job `permissions: pull-requests: write`.")
        else:
            _err(f"The comment could not be posted ({err}).")
    return 0


# ----------------------------------------------------------------------------- compare


def cmd_compare(args) -> int:
    sources = [args.site] + list(args.rivals)

    def one(source: str) -> dict:
        if not Path(source).is_file():
            _err(f"checking {source}")
        return _site(source, args)

    try:
        sites = net.together(sources, one, workers=SITES_AT_ONCE)
    except net.Refused:
        raise  # --public-only turned a site away: the run says which, and exits as a refusal
    except (OSError, ValueError) as err:
        _err(f"Could not read a saved check: {err}")
        return 2
    if args.keep:
        for site in sites:
            _write(str(Path(args.keep) / f"{comparing.site_name(site).replace(':', '-')}.json"), json.dumps(site, indent=2, ensure_ascii=False))
    data = comparing.build(sites)
    _emit(args, {
        "term": lambda: comparing.terminal(data),
        "md": lambda: comparing.markdown(data),
        "json": lambda: json.dumps(data, indent=2, ensure_ascii=False),
        "html": lambda: comparing.html_page(data, title=args.title or "", theme=args.theme, credit=not args.no_credit),
    })
    return 0


# ----------------------------------------------------------------------------- track


def cmd_track(args) -> int:
    root = Path(args.dir)
    day = args.date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    folder = tracking.run_folder(root, day)
    prompts_path = Path(args.prompts) if args.prompts else root / "prompts.json"
    key = os.environ.get(args.key_env, "").strip()
    prompts_file, engines, overrides = None, [], {}
    if args.ask:
        # Everything a paid run needs is looked at before anything runs, so a missing key is not found halfway.
        if not prompts_path.is_file():
            _err(f"No questions to ask: {prompts_path} is not there. Write them once, in the shape `ask` reads: {REPO_URL}#2-what-do-they-say-when-your-buyers-ask")
            return 2
        if not key:
            _err(f"No key found in ${args.key_env}. One OpenRouter key reaches all four engines: https://openrouter.ai/keys")
            return 2
        try:
            prompts_file = asking.load_prompts(prompts_path)
        except (OSError, ValueError, asking.AskError) as err:
            _err(f"Could not read {prompts_path}: {err}")
            return 2
        chosen = _engines(args)
        if chosen is None:
            return 2
        engines, overrides = chosen
    folder.mkdir(parents=True, exist_ok=True)

    # 1. The crawl check, and what changed since the run before.
    _err(f"checking {args.url}")
    site = _site(args.url, args)
    (folder / "site.json").write_text(json.dumps(site, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    before = tracking.earlier(root, day, "site.json")
    site_diff = changes.compare(read_json(before / "site.json"), site) if before else None

    # 2. The answers: asked now (a paid call each, and --ask is the yes), or already in this run's folder.
    answers_path = folder / "answers.json"
    if prompts_file is not None:
        _err("\n" + asking.describe_plan(prompts_file["prompts"], engines, overrides))
        result = asking.run(prompts_file, engines, key, answers_path, overrides=overrides, base_url=args.base_url, parallel=args.parallel, on_answer=_asked)
        _ask_summary(result, answers_path)
    score = None
    snapshot = tracking.load_answers(folder)
    if snapshot is not None:
        waiting = reader.waiting(snapshot["answers"])
        if args.ask and not args.no_read and waiting:
            model = reader.reader_model(args.reader)
            _err("\n" + reader.describe_plan(len(waiting), model))
            read = reader.run(
                snapshot["answers"], snapshot["brand"], snapshot["domain"], snapshot["facts"], folder / "labels.json", key, model,
                base_url=args.base_url, parallel=args.parallel, on_read=lambda a, got, done, total: _err(reader.progress_line(a, got, done, total)),
            )
            _read_summary(read, folder / "labels.json")
        answers_before = tracking.earlier(root, day, "answers.json")
        earlier_answers = tracking.load_answers(answers_before) if answers_before else None
        score = scoring.score_answers(snapshot["answers"], target_domain=snapshot["domain"], prev_answers=earlier_answers["answers"] if earlier_answers else None, brand=snapshot["brand"])
        score["collectedAt"] = snapshot["collectedAt"]
        (folder / "score.json").write_text(json.dumps(score, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        answers_before = None

    # 3. The folder: this run's notes, the history, the latest report, the badge, and the page that says what moved.
    notes = tracking.moved(site, site_diff, score, before.name if before else None, answers_before.name if answers_before else None)
    (folder / "moved.md").write_text(notes, encoding="utf-8")
    rows = tracking.write_history(root, tracking.history_row(day, site, score, tracking.spent(folder)))
    name = (score or {}).get("brand") or comparing.site_name(site)
    said = badges.state(site)
    (root / "report.html").write_text(report_html.render(site=site, score=score, date=(score or {}).get("collectedAt")), encoding="utf-8")
    (root / "badge.svg").write_text(badges.svg(site), encoding="utf-8")
    (root / "README.md").write_text(tracking.readme(root, name, rows, f"{said['label']}: {said['message']}"), encoding="utf-8")
    _err(f"\nwrote {root / 'README.md'}, {root / 'report.html'}, {root / 'badge.svg'} and {folder}")
    if not args.quiet:
        _out(f"# {name}: {tracking.date_words(day)}\n\n{notes}")
    if args.fail_on and sitecheck.worst_at_or_above(site, args.fail_on):
        _err(f"failing: a problem at {args.fail_on} or above was found.")
        return 1
    return 0


# ----------------------------------------------------------------------------- main


def _add_check_options(parser: argparse.ArgumentParser) -> None:
    """How a site is checked, for every command that checks one."""
    parser.add_argument("--page", action="append", metavar="PATH", help="also read this page, e.g. --page /plans (repeatable)")
    parser.add_argument("--archetype", choices=sitecheck.ARCHETYPES, help="the kind of business, for the facts that kind should state as data")
    parser.add_argument("--no-probe", action="store_true", help="do not send requests under the AI crawlers' names")
    parser.add_argument("--ignore", action="append", metavar="CHECK", help="leave a check out of the count, by its id (e.g. indexable on a preview host that marks every page noindex); it is still shown, as a note (repeatable)")
    parser.add_argument("--max-sitemaps", type=int, default=10, help="how many sitemap files to read (default 10; the rest are counted, not read)")
    parser.add_argument("--timeout", type=float, default=15.0, help="seconds to wait for each request (default 15)")
    parser.add_argument("--public-only", action="store_true", help=PUBLIC_ONLY_HELP)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="marsell-aeo",
        description="See what AI answer engines can read on a site, and what they say about a business.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"marsell-aeo {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="command")

    check = sub.add_parser("check", help="can AI crawlers reach and read this site", formatter_class=argparse.RawDescriptionHelpFormatter)
    check.add_argument("url", help="the site, e.g. https://example.com")
    _add_check_options(check)
    check.add_argument("--fail-on", choices=sitecheck.SEVERITIES, help="exit 1 when a problem at this severity or above is found (for CI)")
    check.add_argument("-v", "--verbose", action="store_true", help="in a terminal, show what each passed check measured")
    _add_output(check)
    check.set_defaults(run=cmd_check)

    compare = sub.add_parser("compare", help="your site beside the rivals you name: the same check of each, on one page")
    compare.add_argument("site", help="your site: an address, or a JSON file saved by `check --json`")
    compare.add_argument("rivals", nargs="+", help="the sites to put beside it, each an address or a saved check")
    _add_check_options(compare)
    compare.add_argument("--keep", metavar="DIR", help="also save each site's own check in this folder, one JSON file a site")
    compare.add_argument("--title", help="the page's headline (default: your site's address)")
    compare.add_argument("--theme", choices=("auto", "light", "dark"), default="auto", help="auto follows the reader's system (the default)")
    compare.add_argument("--no-credit", action="store_true", help="leave the Marsell card out of the footer")
    _add_output(compare)
    compare.set_defaults(run=cmd_compare)

    track = sub.add_parser("track", help="this week's run, kept in a folder of your repo with what moved since the last one")
    track.add_argument("url", help="the site, e.g. https://example.com")
    track.add_argument("--dir", default="aeo", help="the folder the runs are kept in (default aeo)")
    track.add_argument("--ask", action="store_true", help="also ask the engines the questions in the prompts file. Every answer is a paid call on your OpenRouter key, and this flag is the yes")
    track.add_argument("--prompts", help="the questions (default: prompts.json in the folder)")
    track.add_argument("--no-read", action="store_true", help="with --ask: do not have a model read the answers; they stay unread until you or your agent label them")
    track.add_argument("--reader", metavar="MODEL", help=f"the model that reads the answers, as OpenRouter names it (default {reader.DEFAULT_READER})")
    track.add_argument("--engines", help=f"comma-separated, from {', '.join(asking.ENGINES)} (default: all four)")
    track.add_argument("--model", action="append", metavar="ENGINE=ID", help="ask an engine on another model")
    track.add_argument("--parallel", type=int, default=4, help="calls in flight at once (default 4)")
    track.add_argument("--key-env", default="OPENROUTER_API_KEY", help="the environment variable holding the key (default OPENROUTER_API_KEY)")
    track.add_argument("--fail-on", choices=sitecheck.SEVERITIES, help="exit 1 when the check finds a problem at this severity or above; the run is kept first")
    _add_check_options(track)
    track.add_argument("-q", "--quiet", action="store_true", help="print nothing; write only the folder")
    track.add_argument("--base-url", default=os.environ.get("OPENROUTER_BASE_URL", asking.DEFAULT_BASE_URL), help=argparse.SUPPRESS)
    track.add_argument("--date", help=argparse.SUPPRESS)  # the run's day, for a test or for filling in a missed one
    track.set_defaults(run=cmd_track)

    diff = sub.add_parser("diff", help="what changed between two crawl checks: what broke, what was fixed, which crawlers were shut out")
    diff.add_argument("before", help="the earlier check: a JSON file saved by `check --json`, or an address to check now")
    diff.add_argument("after", help="the later check: a saved file, or an address to check now")
    _add_check_options(diff)
    diff.add_argument("--fail-on", choices=sitecheck.SEVERITIES, help="exit 1 when the later check holds a new problem at this severity or above")
    diff.add_argument("--format", choices=("md", "json"), default="md")
    diff.add_argument("-o", "--output", help="write to this file instead of the screen")
    diff.set_defaults(run=cmd_diff)

    badge = sub.add_parser("badge", help="a badge for a README or a site's footer: whether AI engines can read the site")
    badge.add_argument("site", help="a JSON file saved by `check --json`, or an address to check now")
    _add_check_options(badge)
    badge.add_argument("-o", "--output", default="badge.svg", help="where the SVG goes (default badge.svg)")
    badge.add_argument("--endpoint", metavar="FILE", help="also write the JSON a shields.io endpoint badge reads")
    badge.set_defaults(run=cmd_badge)

    comment = sub.add_parser("comment", help="in GitHub Actions: say on the pull request what the change broke for AI crawlers")
    comment.add_argument("--report", required=True, help="the check of what the pull request builds, saved by `check --json`")
    comment.add_argument("--base", help="the check of the live site, to report only what the change did")
    comment.add_argument("--at", choices=sitecheck.SEVERITIES, default="high", help="comment on a problem at this severity or above (default high). A crawler newly shut out is always reported")
    comment.add_argument("--ignore", action="append", metavar="CHECK", help="leave a check out, by its id (repeatable)")
    comment.add_argument("--repo", help="owner/name (default: the repository the run is for)")
    comment.add_argument("--pr", type=int, help="the pull request's number (default: the one the run is for)")
    comment.add_argument("--token-env", default="GITHUB_TOKEN", help="the environment variable holding the token (default GITHUB_TOKEN)")
    comment.add_argument("--dry-run", action="store_true", help="print the comment and post nothing")
    comment.set_defaults(run=cmd_comment)

    ask = sub.add_parser("ask", help="ask ChatGPT, Claude, Gemini and Perplexity your buyers' questions (your OpenRouter key)")
    ask.add_argument("prompts", help="a JSON file: {brand, domain, facts, prompts: [{id, text, cohort}]}")
    ask.add_argument("-o", "--output", default="answers.json", help="where the answers go (default answers.json); a rerun asks only what is missing")
    ask.add_argument("--engines", help=f"comma-separated, from {', '.join(asking.ENGINES)} (default: all four)")
    ask.add_argument("--model", action="append", metavar="ENGINE=ID", help="ask an engine on another model, e.g. --model chatgpt=openai/gpt-5.5")
    ask.add_argument("--yes", action="store_true", help="send without asking first (each answer is a paid call)")
    ask.add_argument("--dry-run", action="store_true", help="show the plan and send nothing")
    ask.add_argument("--fresh", action="store_true", help="ask everything again, ignoring answers already in the output file")
    ask.add_argument("--parallel", type=int, default=4, help="calls in flight at once (default 4)")
    ask.add_argument("--key-env", default="OPENROUTER_API_KEY", help="the environment variable holding the key (default OPENROUTER_API_KEY)")
    ask.add_argument("--base-url", default=os.environ.get("OPENROUTER_BASE_URL", asking.DEFAULT_BASE_URL), help=argparse.SUPPRESS)
    ask.set_defaults(run=cmd_ask)

    read = sub.add_parser("read", help="print collected answers so each can be read and labelled")
    read.add_argument("answers")
    read.add_argument("--labels", help="a labels file already started")
    read.add_argument("--engine", help="one engine only")
    read.add_argument("--prompt", help="one question only, by its id")
    read.add_argument("--unlabelled", action="store_true", help="only the answers with no labels yet")
    read.add_argument("--template", action="store_true", help="print an empty labels file for these answers instead")
    read.add_argument("-o", "--output", help="write to this file instead of the screen")
    read.set_defaults(run=cmd_read)

    label = sub.add_parser("label", help="have a model read the answers and write the labels, for a run nobody is there to read (your OpenRouter key)")
    label.add_argument("answers", help="the answers file")
    label.add_argument("-o", "--output", default="labels.json", help="where the labels go (default labels.json); a rerun reads only what is still unread")
    label.add_argument("--reader", metavar="MODEL", help=f"the model that reads, as OpenRouter names it (default {reader.DEFAULT_READER})")
    label.add_argument("--yes", action="store_true", help="send without asking first (each reading is a paid call)")
    label.add_argument("--dry-run", action="store_true", help="show the plan and send nothing")
    label.add_argument("--parallel", type=int, default=4, help="calls in flight at once (default 4)")
    label.add_argument("--key-env", default="OPENROUTER_API_KEY", help="the environment variable holding the key (default OPENROUTER_API_KEY)")
    label.add_argument("--base-url", default=os.environ.get("OPENROUTER_BASE_URL", asking.DEFAULT_BASE_URL), help=argparse.SUPPRESS)
    label.set_defaults(run=cmd_label)

    score = sub.add_parser("score", help="count cited, named and recommended, and list what to do")
    score.add_argument("answers", help="the answers file (from `ask`, or written by hand in the same shape)")
    score.add_argument("--labels", help="a labels file: {labels: {answerId: {recommended, proseNamed, rivals, wrongClaims, otherBrandMixup, note}}}")
    score.add_argument("--merge", action="store_true", help="write the labels into the answers file, so it stands alone as next time's --prev")
    score.add_argument("--prev", help="an earlier answers file, to show what moved")
    score.add_argument("--domain", default="", help="the business's domain, when the answers file does not say")
    _add_output(score)
    score.set_defaults(run=cmd_score)

    report = sub.add_parser("report", help="one HTML page with the site check, the answers, or both")
    report.add_argument("--site", help="an address to check now, or a JSON file saved by `check --json`")
    report.add_argument("--answers", help="an answers file")
    report.add_argument("--labels")
    report.add_argument("--prev")
    report.add_argument("--domain", default="")
    report.add_argument("--page", action="append", metavar="PATH")
    report.add_argument("--archetype", choices=sitecheck.ARCHETYPES)
    report.add_argument("--title", help="the report's headline (default: the brand or the address)")
    report.add_argument("--theme", choices=("auto", "light", "dark"), default="auto", help="auto follows the reader's system (the default)")
    report.add_argument("--no-credit", action="store_true", help="leave the Marsell card out of the footer, for a report you hand to a client")
    report.add_argument("-o", "--output", default="aeo-report.html")
    report.add_argument("-q", "--quiet", action="store_true")
    report.set_defaults(run=cmd_report)

    llms = sub.add_parser("llms", help="write a starting llms.txt from the site's sitemap")
    llms.add_argument("url")
    llms.add_argument("-o", "--output")
    llms.add_argument("--max-pages", type=int, default=60, help="how many pages to read for titles and descriptions (default 60)")
    llms.add_argument("--timeout", type=float, default=15.0)
    llms.add_argument("--public-only", action="store_true", help=PUBLIC_ONLY_HELP)
    llms.set_defaults(run=cmd_llms)

    bots = sub.add_parser("bots", help="the AI crawlers this tool knows, with each maker's own page")
    bots.add_argument("--robots", action="store_true", help="print robots.txt lines that let the answer crawlers in")
    bots.add_argument("--format", choices=("md", "json"), default="md")
    bots.set_defaults(run=cmd_bots)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:
            pass
    parser = build_parser()
    argv = list(sys.argv[1:] if argv is None else argv)
    # `marsell-aeo https://example.com` means check.
    if argv and argv[0] not in ("-h", "--help", "--version") and argv[0] not in parser._subparsers._group_actions[0].choices:  # type: ignore[union-attr]
        argv.insert(0, "check")
    args = parser.parse_args(argv)
    if not getattr(args, "run", None):
        parser.print_help()
        return 0
    # Set for the whole run and never switched back off by it: a host turns it on, and no argument a stranger supplies undoes it.
    if getattr(args, "public_only", False) or os.environ.get("MARSELL_AEO_PUBLIC_ONLY", "").strip() == "1":
        net.public_only()
    try:
        return int(args.run(args) or 0)
    except net.Refused as err:
        _err(f"marsell-aeo: {err}")
        return REFUSED
    except KeyboardInterrupt:
        _err("\nStopped.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
