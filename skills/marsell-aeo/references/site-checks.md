# Technical AEO Site Checks (RFC 9309 & Freshness)

Before writing new content or pitching third-party lists, verify that AI search and grounding crawlers can actually fetch, read, and trust the site.

## 1. RFC 9309 `robots.txt` correctness

Many naive robots parsers produce false positives or miss real blocks. `scripts/site_check.py` enforces RFC 9309 directly:
- **Empty `Disallow:` means allow all**, never block all.
- **Longest-match path precedence:** Compare all matching `Allow` and `Disallow` rules for a path; the longest matching rule wins, and ties break in favor of `Allow`.
- **Wildcards:** Support `*` (zero or more characters) and `$` (end-of-path anchor).
- **Specific group overrides `*`:** If a bot has its own matching `User-agent:` group, do not apply the generic `User-agent: *` group to that bot.
- **Unread `robots.txt`:** If fetching `/robots.txt` fails with a network/timeout error or 5xx, report policy as `"unknown"` rather than assuming allowed.

## 2. Split the 16 AI bots by role (`search`, `grounding`, `training`)

Blocking training crawlers is a legitimate business policy choice and should never be flagged as a critical search outage. Classify bots into three distinct roles:

| Role | Bots | Severity if blocked |
|---|---|---|
| `search` (AI search indexes) | `OAI-SearchBot`, `PerplexityBot`, `Claude-SearchBot`, `Googlebot`, `Bingbot`, `Applebot` | `critical` (explicit block) / `high` (wildcard `*` block) |
| `grounding` (live user-triggered retrieval) | `ChatGPT-User`, `Perplexity-User`, `Claude-User` | `critical` (explicit block) / `high` (wildcard `*` block) |
| `training` (model pre-training opt-out) | `GPTBot`, `ClaudeBot`, `Google-Extended`, `Applebot-Extended`, `CCBot`, `Bytespider`, `Meta-ExternalAgent` | `low` (informational only; does not block live search retrieval) |

## 3. Check key paths and content subdomains

A site can allow `/` while accidentally blocking `/docs`, `/pricing`, `/blog`, `/compare`, or a separately hosted `docs.<domain>`, `blog.<domain>`, or `help.<domain>` subdomain. Always test key paths and existing content subdomains directly.

## 4. AI user-agent WAF / challenge probe (with IP caveat)

CDNs and WAFs frequently allow bots in `robots.txt` while blocking them with `403`, `429`, `503`, or a JavaScript challenge interstitial at the edge. Sending a `GET` request with an AI crawler `User-Agent` (such as `OAI-SearchBot` or `PerplexityBot`) catches naive UA-based firewall blocks.
- **Important caveat:** Because a local audit script does not run from OpenAI's or Perplexity's verified IP ranges, a `403` / challenge response might reflect IP-verified allowlisting rather than a real block. Always label this finding `medium` and ask the site owner to verify CDN logs or WAF rules for verified bot IPs.

## 5. Sitemap `<lastmod>`, raw-HTML pricing, and JS-only shells

- **Uniform `<lastmod>` cluster:** If a sitemap has more than 20 URLs and >80% share the exact same `<lastmod>` date (a common bulk-deploy artifact), flag it as `low` / `medium` freshness noise and update `<lastmod>` to real page modification dates.
- **Raw-HTML pricing & copy:** Fetch the initial HTML response without executing JavaScript. If the body contains almost no readable text (`< 120` words with an app root div) or `/pricing` contains no visible price/currency figures in raw HTML, flag it so server-side rendering or pre-rendered static HTML can be added.
- **Canonical and `noindex`:** Flag pages carrying `<meta name="robots" content="...noindex...">` or `X-Robots-Tag: noindex`, or a canonical pointing to a different domain/path unexpectedly.
