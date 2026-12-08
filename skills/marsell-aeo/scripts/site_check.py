#!/usr/bin/env python3
"""Zero-dependency technical AEO & GEO site checker (RFC 9309 robots.txt, AI bot roles, sitemap freshness, raw HTML)."""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, asdict
from typing import Any

AI_BOTS: tuple[tuple[str, str], ...] = (
    # Search index bots
    ("OAI-SearchBot", "search"),
    ("PerplexityBot", "search"),
    ("Claude-SearchBot", "search"),
    ("Googlebot", "search"),
    ("Bingbot", "search"),
    ("Applebot", "search"),
    # Live user-triggered grounding bots
    ("ChatGPT-User", "grounding"),
    ("Perplexity-User", "grounding"),
    ("Claude-User", "grounding"),
    # Model pre-training bots (opt-out is informational, not a search outage)
    ("GPTBot", "training"),
    ("ClaudeBot", "training"),
    ("Google-Extended", "training"),
    ("Applebot-Extended", "training"),
    ("CCBot", "training"),
    ("Bytespider", "training"),
    ("Meta-ExternalAgent", "training"),
)

KEY_PATHS: tuple[str, ...] = ("/", "/pricing", "/docs", "/blog", "/compare")
SUBDOMAINS: tuple[str, ...] = ("docs", "blog", "help")
PROBE_BOTS: tuple[str, ...] = ("OAI-SearchBot", "PerplexityBot", "Claude-SearchBot")

CHALLENGE_MARKERS = (
    "cf-browser-verification",
    "attention required! | cloudflare",
    "just a moment...",
    "enable javascript and cookies to continue",
    "verify you are human",
    "px-captcha",
    "akamai bot manager",
)

PRICE_RE = re.compile(
    r"(?:[$€£¥]\s?\d[\d,]*(?:\.\d{1,2})?|\b\d[\d,]*(?:\.\d{1,2})?\s?(?:USD|EUR|GBP|/\s?mo|/\s?month|a month|per month)\b)",
    re.IGNORECASE,
)


@dataclass
class RobotsRule:
    allow: bool
    pattern: str


@dataclass
class RobotsGroup:
    agents: list[str]
    rules: list[RobotsRule]


def parse_robots(text: str) -> tuple[list[RobotsGroup], list[str]]:
    """Parse robots.txt per RFC 9309: groups of user-agents + Allow/Disallow rules + Sitemap directives."""
    groups: list[RobotsGroup] = []
    sitemaps: list[str] = []
    current_agents: list[str] = []
    current_rules: list[RobotsRule] = []
    saw_rule = False

    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        field, value = line.split(":", 1)
        key = field.strip().lower()
        val = value.strip()

        if key == "sitemap":
            if val:
                sitemaps.append(val)
            continue

        if key == "user-agent":
            if saw_rule and current_agents:
                groups.append(RobotsGroup(agents=current_agents, rules=current_rules))
                current_agents = []
                current_rules = []
                saw_rule = False
            if val:
                current_agents.append(val.lower())
        elif key in ("allow", "disallow"):
            if not current_agents:
                continue
            saw_rule = True
            # RFC 9309 Section 2.2.2: an empty Disallow line means allow everything (no-op disallow).
            if key == "disallow" and val == "":
                continue
            if val == "":
                continue
            current_rules.append(RobotsRule(allow=(key == "allow"), pattern=val))

    if current_agents:
        groups.append(RobotsGroup(agents=current_agents, rules=current_rules))

    return groups, sitemaps


def _robots_pattern_regex(pattern: str) -> re.Pattern[str]:
    anchored_end = pattern.endswith("$")
    core = pattern[:-1] if anchored_end else pattern
    parts = [re.escape(part) for part in core.split("*")]
    regex = "^" + ".*".join(parts) + ("$" if anchored_end else "")
    return re.compile(regex)


def evaluate_robots(
    groups: list[RobotsGroup],
    bot_name: str,
    path: str = "/",
) -> tuple[bool, str]:
    """Return (allowed, matched_via) where matched_via is 'explicit', 'wildcard', or 'default'."""
    bot_lower = bot_name.lower()
    specific_rules: list[RobotsRule] = []
    wildcard_rules: list[RobotsRule] = []

    for group in groups:
        if any(agent == bot_lower for agent in group.agents):
            specific_rules.extend(group.rules)
        elif any(agent == "*" for agent in group.agents):
            wildcard_rules.extend(group.rules)

    if specific_rules:
        rules = specific_rules
        via = "explicit"
    elif wildcard_rules:
        rules = wildcard_rules
        via = "wildcard"
    else:
        return True, "default"

    best_len = -1
    best_allow = True
    for rule in rules:
        if _robots_pattern_regex(rule.pattern).search(path):
            rule_len = len(rule.pattern)
            # RFC 9309: longest match wins; on equal length, Allow takes precedence over Disallow.
            if rule_len > best_len or (rule_len == best_len and rule.allow):
                best_len = rule_len
                best_allow = rule.allow

    if best_len == -1:
        return True, "default"
    return best_allow, via


def parse_sitemap_lastmod(xml_text: str) -> tuple[list[str], list[str]]:
    """Return (lastmod_dates, child_sitemap_urls) from a sitemap XML string."""
    dates: list[str] = []
    child_sitemaps: list[str] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return dates, child_sitemaps

    for elem in root.iter():
        tag = elem.tag.rsplit("}", 1)[-1].lower()
        if tag == "sitemap":
            for child in elem:
                if child.tag.rsplit("}", 1)[-1].lower() == "loc" and child.text:
                    child_sitemaps.append(child.text.strip())
        elif tag == "url":
            for child in elem:
                if child.tag.rsplit("}", 1)[-1].lower() == "lastmod" and child.text:
                    dates.append(child.text.strip()[:10])
    return dates, child_sitemaps


def analyze_lastmod_uniformity(dates: list[str]) -> dict[str, Any]:
    """Flag sitemaps where >20 URLs exist and >=80% share a single identical <lastmod> date."""
    total = len(dates)
    if total == 0:
        return {"total": 0, "unique": 0, "uniform": False, "topDate": None, "topShare": 0.0}
    counts = Counter(dates)
    top_date, top_count = counts.most_common(1)[0]
    share = top_count / total
    uniform = total > 20 and share >= 0.8
    return {
        "total": total,
        "unique": len(counts),
        "uniform": uniform,
        "topDate": top_date,
        "topCount": top_count,
        "topShare": round(share, 3),
    }


def inspect_html(html: str, headers: dict[str, str] | None = None, path: str = "/") -> dict[str, Any]:
    """Inspect initial raw HTML (without executing JS) for readability, pricing, noindex, and canonical."""
    hdrs = {k.lower(): v for k, v in (headers or {}).items()}
    canonical_match = re.search(
        r'<link\b[^>]*rel=["\']canonical["\'][^>]*href=["\']([^"\']+)["\']|'
        r'<link\b[^>]*href=["\']([^"\']+)["\'][^>]*rel=["\']canonical["\']',
        html,
        re.IGNORECASE,
    )
    canonical = (canonical_match.group(1) or canonical_match.group(2)).strip() if canonical_match else None

    meta_robots = re.findall(
        r'<meta\b[^>]*name=["\']robots["\'][^>]*content=["\']([^"\']+)["\']|'
        r'<meta\b[^>]*content=["\']([^"\']+)["\'][^>]*name=["\']robots["\']',
        html,
        re.IGNORECASE,
    )
    meta_tokens = " ".join((a or b) for a, b in meta_robots).lower()
    x_robots = hdrs.get("x-robots-tag", "").lower()
    noindex = ("noindex" in meta_tokens) or ("noindex" in x_robots)

    cleaned = re.sub(r"<(script|style|noscript|svg)[^>]*>[\s\S]*?</\1>", " ", html, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", cleaned)
    words = [w for w in re.split(r"\s+", text) if w]
    word_count = len(words)

    spa_root = bool(re.search(r'<div\b[^>]*id=["\'](?:root|app|__next|__nuxt)["\']', html, re.IGNORECASE))
    js_shell = word_count < 120 and spa_root

    has_price = bool(PRICE_RE.search(text)) if "pricing" in path.lower() else None

    return {
        "wordCount": word_count,
        "jsOnlyShell": js_shell,
        "noindex": noindex,
        "canonical": canonical,
        "rawPricingVisible": has_price,
    }


def fetch_url(url: str, user_agent: str = "marsell-aeo-audit/1.0", timeout: float = 12.0) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": user_agent, "Accept": "text/html,application/xml,text/plain,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(512 * 1024).decode("utf-8", errors="replace")
            return {
                "ok": True,
                "status": resp.status,
                "url": resp.geturl(),
                "headers": dict(resp.headers.items()),
                "body": body,
                "error": None,
            }
    except urllib.error.HTTPError as err:
        body = ""
        try:
            body = err.read(64 * 1024).decode("utf-8", errors="replace")
        except Exception:
            pass
        return {
            "ok": False,
            "status": err.code,
            "url": url,
            "headers": dict(err.headers.items()) if err.headers else {},
            "body": body,
            "error": f"HTTP {err.code}",
        }
    except Exception as err:
        return {"ok": False, "status": 0, "url": url, "headers": {}, "body": "", "error": str(err)}


def audit_site(origin: str, timeout: float = 12.0) -> dict[str, Any]:
    parsed = urllib.parse.urlparse(origin if "://" in origin else f"https://{origin}")
    base = f"{parsed.scheme}://{parsed.netloc}"
    host = parsed.hostname or ""
    bare_domain = host[4:] if host.startswith("www.") else host

    findings: list[dict[str, Any]] = []

    # 1. robots.txt across primary origin
    robots_resp = fetch_url(f"{base}/robots.txt", timeout=timeout)
    robots_status = "unknown"
    bot_matrix: dict[str, Any] = {}
    sitemaps: list[str] = []

    if robots_resp["status"] == 200:
        robots_status = "ok"
        groups, sitemaps = parse_robots(robots_resp["body"])
        for bot, role in AI_BOTS:
            blocked_paths: list[str] = []
            via = "default"
            for path in KEY_PATHS:
                allowed, matched_via = evaluate_robots(groups, bot, path)
                if not allowed:
                    blocked_paths.append(path)
                    if matched_via == "explicit":
                        via = "explicit"
                    elif via == "default":
                        via = matched_via
            bot_matrix[bot] = {"role": role, "blockedPaths": blocked_paths, "via": via}
            if blocked_paths:
                if role in ("search", "grounding"):
                    sev = "critical" if via == "explicit" else "high"
                    findings.append({
                        "severity": sev,
                        "code": "ai_bot_blocked",
                        "bot": bot,
                        "role": role,
                        "via": via,
                        "paths": blocked_paths,
                        "message": f"{bot} ({role}) is blocked on {', '.join(blocked_paths)} via {via} robots.txt rule.",
                    })
                else:
                    findings.append({
                        "severity": "low",
                        "code": "training_bot_blocked",
                        "bot": bot,
                        "role": role,
                        "via": via,
                        "paths": blocked_paths,
                        "message": f"{bot} (training opt-out) is blocked on {', '.join(blocked_paths)}. Does not hide live AI search citations.",
                    })
    elif robots_resp["status"] == 404:
        robots_status = "missing"
    else:
        robots_status = "unknown"
        findings.append({
            "severity": "medium",
            "code": "robots_unreadable",
            "message": f"Could not read {base}/robots.txt ({robots_resp['error'] or robots_resp['status']}); bot policy is unknown.",
        })

    # 2. Content subdomains (docs.*, blog.*, help.*)
    subdomain_results: dict[str, Any] = {}
    if bare_domain and "." in bare_domain:
        for sub in SUBDOMAINS:
            sub_origin = f"https://{sub}.{bare_domain}"
            sub_resp = fetch_url(f"{sub_origin}/robots.txt", timeout=min(timeout, 6.0))
            if sub_resp["status"] == 200:
                sub_groups, _ = parse_robots(sub_resp["body"])
                sub_blocked = []
                for bot, role in AI_BOTS:
                    if role not in ("search", "grounding"):
                        continue
                    allowed, via = evaluate_robots(sub_groups, bot, "/")
                    if not allowed:
                        sub_blocked.append({"bot": bot, "role": role, "via": via})
                subdomain_results[sub_origin] = {"status": 200, "blockedSearchOrGrounding": sub_blocked}
                if sub_blocked:
                    findings.append({
                        "severity": "critical" if any(b["via"] == "explicit" for b in sub_blocked) else "high",
                        "code": "subdomain_ai_bot_blocked",
                        "origin": sub_origin,
                        "bots": [b["bot"] for b in sub_blocked],
                        "message": f"{sub_origin}/robots.txt blocks search/grounding bots: {', '.join(b['bot'] for b in sub_blocked)}.",
                    })

    # 3. AI user-agent WAF / challenge probe
    waf_probes: list[dict[str, Any]] = []
    for bot in PROBE_BOTS:
        probe = fetch_url(base, user_agent=f"Mozilla/5.0 (compatible; {bot}/1.0)", timeout=timeout)
        lower_body = probe["body"].lower()
        challenged = (probe["status"] in (403, 429, 503)) or any(m in lower_body for m in CHALLENGE_MARKERS)
        waf_probes.append({"bot": bot, "status": probe["status"], "challenged": challenged})
        if challenged:
            findings.append({
                "severity": "medium",
                "code": "ai_ua_waf_probe",
                "bot": bot,
                "status": probe["status"],
                "message": (
                    f"Request with {bot} User-Agent received status {probe['status']} or bot challenge. "
                    "Verify in CDN/WAF logs whether verified bot IP ranges are allowlisted."
                ),
            })

    # 4. Sitemap <lastmod> freshness check
    sitemap_urls = sitemaps or [f"{base}/sitemap.xml"]
    all_dates: list[str] = []
    checked_sitemaps: list[str] = []
    for sm_url in sitemap_urls[:3]:
        sm_resp = fetch_url(sm_url, timeout=timeout)
        if sm_resp["status"] == 200:
            checked_sitemaps.append(sm_url)
            dates, children = parse_sitemap_lastmod(sm_resp["body"])
            all_dates.extend(dates)
            for child_url in children[:3]:
                child_resp = fetch_url(child_url, timeout=timeout)
                if child_resp["status"] == 200:
                    checked_sitemaps.append(child_url)
                    c_dates, _ = parse_sitemap_lastmod(child_resp["body"])
                    all_dates.extend(c_dates)

    lastmod_summary = analyze_lastmod_uniformity(all_dates)
    if lastmod_summary["uniform"]:
        findings.append({
            "severity": "low",
            "code": "sitemap_uniform_lastmod",
            "detail": lastmod_summary,
            "message": (
                f"Sitemap has {lastmod_summary['total']} <lastmod> dates and {int(lastmod_summary['topShare'] * 100)}% "
                f"share the identical date {lastmod_summary['topDate']}. Use real page update dates."
            ),
        })

    # 5. Raw HTML checks on homepage and /pricing
    page_checks: dict[str, Any] = {}
    for path in ("/", "/pricing"):
        resp = fetch_url(f"{base}{path}", timeout=timeout)
        if resp["status"] == 200:
            info = inspect_html(resp["body"], resp["headers"], path=path)
            page_checks[path] = info
            if info["noindex"]:
                findings.append({
                    "severity": "critical",
                    "code": "page_noindex",
                    "path": path,
                    "message": f"{path} sends a noindex directive in HTML or X-Robots-Tag.",
                })
            if info["jsOnlyShell"]:
                findings.append({
                    "severity": "high",
                    "code": "js_only_shell",
                    "path": path,
                    "wordCount": info["wordCount"],
                    "message": f"{path} rendered only {info['wordCount']} words in raw HTML inside an SPA root; AI crawlers may see an empty shell.",
                })
            if path == "/pricing" and info["rawPricingVisible"] is False:
                findings.append({
                    "severity": "medium",
                    "code": "pricing_missing_raw_html",
                    "path": path,
                    "message": "/pricing returned 200 OK but no visible price/currency figures were found in raw HTML.",
                })

    # 6. Check llms.txt presence (informational)
    llms_resp = fetch_url(f"{base}/llms.txt", timeout=min(timeout, 6.0))

    return {
        "origin": base,
        "robotsStatus": robots_status,
        "bots": bot_matrix,
        "subdomains": subdomain_results,
        "wafProbes": waf_probes,
        "sitemapsChecked": checked_sitemaps,
        "sitemapLastmod": lastmod_summary,
        "pages": page_checks,
        "llmsTxt": {"present": llms_resp["status"] == 200, "status": llms_resp["status"]},
        "findings": findings,
    }


def format_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Technical AEO Site Check: {report['origin']}",
        "",
        f"- **robots.txt:** {report['robotsStatus']}",
        f"- **llms.txt:** {'present' if report['llmsTxt']['present'] else 'not found'} (HTTP {report['llmsTxt']['status']})",
        f"- **Sitemap lastmod dates checked:** {report['sitemapLastmod']['total']} ({report['sitemapLastmod']['unique']} unique)",
        "",
        "## Findings",
        "",
    ]
    if not report["findings"]:
        lines.append("No technical AEO blockers detected.")
    else:
        for f in report["findings"]:
            lines.append(f"- **[{f['severity'].upper()}]** `{f['code']}`: {f['message']}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run technical AEO & GEO crawlability checks on a site.")
    parser.add_argument("origin", help="Website origin or URL, e.g. https://example.com")
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument("--timeout", type=float, default=12.0)
    args = parser.parse_args(argv)

    report = audit_site(args.origin, timeout=args.timeout)
    if args.format == "markdown":
        sys.stdout.write(format_markdown(report))
    else:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
