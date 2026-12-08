"""The command line: check a site, ask the engines, read and score their answers, write the report."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import List, Optional

from . import REPO_URL, __version__, read_json, ask as asking, bots as botlist, llms as llmstxt, report_html, report_text, score as scoring, sitecheck

EPILOG = f"""
examples:
  marsell-aeo check https://example.com                     what AI crawlers can reach and read
  marsell-aeo check https://example.com --html report.html  the same, as a page to share
  marsell-aeo check https://example.com --fail-on high      for CI: exit 1 on a high or critical problem
  marsell-aeo ask prompts.json -o answers.json              ask ChatGPT, Claude, Gemini and Perplexity
  marsell-aeo read answers.json --unlabelled                print the answers still to be read
  marsell-aeo score answers.json --labels labels.json       cited, named, recommended, and what to do
  marsell-aeo report --site https://example.com --answers answers.json -o report.html
  marsell-aeo llms https://example.com -o llms.txt          a starting llms.txt from the sitemap

docs: {REPO_URL}
"""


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


def cmd_check(args) -> int:
    site = sitecheck.audit_site(args.url, extra_pages=args.page, archetype=args.archetype, timeout=args.timeout, max_sitemaps=args.max_sitemaps, probe=not args.no_probe)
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
    engines = [scoring.engine_id(e) for e in (args.engines.split(",") if args.engines else asking.ENGINES)]
    unknown = [e for e in engines if e not in asking.ENGINES]
    if unknown:
        _err(f"Unknown engine: {', '.join(unknown)}. Choose from {', '.join(asking.ENGINES)}.")
        return 2
    overrides = {}
    for pair in args.model or []:
        name, _, model = pair.partition("=")
        overrides[scoring.engine_id(name)] = model.strip()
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
    if not args.yes:
        if not sys.stdin.isatty():
            _err("\nNothing was sent. Add --yes to ask.")
            return 0
        sys.stderr.write(f"\nAsk these {len(todo)} now? [y/N] ")
        sys.stderr.flush()
        if sys.stdin.readline().strip().lower() not in ("y", "yes"):
            _err("Nothing was sent.")
            return 0

    def progress(row: dict, finished: int, total: int) -> None:
        state = "answered" if row["status"] == "answered" else row.get("error") or row["status"]
        cites = ""
        if row["status"] == "answered":
            sources = len(row.get("citations") or [])
            cites = ", no web search" if row.get("searched") is False else f", {sources} {'source' if sources == 1 else 'sources'}"
        _err(f"  [{finished}/{total}] {scoring.engine_label(row['engine']):<11} {row['promptText'][:60]:<60} {state}{cites}")

    result = asking.run(prompts_file, engines, key, out_path, overrides=overrides, base_url=args.base_url, parallel=args.parallel, fresh=args.fresh, on_answer=progress)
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
    _err(f"Next: read them (marsell-aeo read {out_path} --unlabelled), label what each says, then score.")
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
        if Path(args.site).is_file():
            site = read_json(args.site)
        else:
            site = sitecheck.audit_site(args.site, extra_pages=args.page, archetype=args.archetype)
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


# ----------------------------------------------------------------------------- main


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
    check.add_argument("--page", action="append", metavar="PATH", help="also read this page, e.g. --page /plans (repeatable)")
    check.add_argument("--archetype", choices=sitecheck.ARCHETYPES, help="the kind of business, for the facts that kind should state as data")
    check.add_argument("--fail-on", choices=sitecheck.SEVERITIES, help="exit 1 when a problem at this severity or above is found (for CI)")
    check.add_argument("--no-probe", action="store_true", help="do not send requests under the AI crawlers' names")
    check.add_argument("--max-sitemaps", type=int, default=10, help="how many sitemap files to read (default 10; the rest are counted, not read)")
    check.add_argument("--timeout", type=float, default=15.0, help="seconds to wait for each request (default 15)")
    check.add_argument("-v", "--verbose", action="store_true", help="in a terminal, show what each passed check measured")
    _add_output(check)
    check.set_defaults(run=cmd_check)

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
    try:
        return int(args.run(args) or 0)
    except KeyboardInterrupt:
        _err("\nStopped.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
