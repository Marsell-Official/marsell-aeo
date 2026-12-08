# marsell-aeo

Free, MIT-licensed **Answer Engine Optimization (AEO) & GEO** audit skill and zero-dependency Python toolkit for Claude Code, Antigravity, Codex, and Cursor.

Audits how AI answer engines (ChatGPT, Claude, Gemini, Perplexity, and Google AI Overviews) discover, cite, and recommend any business across **8 business archetypes**: SaaS / developer tools, DTC ecommerce, local services, law / regulated practices, creators, personal brands / consultants, creative studios / agencies, and B2B enterprise.

Works 100% standalone with zero API keys or accounts. When you want weekly automated tracking, fact-checked answer pages, and outreach, it optionally connects to [Marsell's OAuth MCP server](https://getmarsell.com/mcp).

## What is included

- **`skills/marsell-aeo/SKILL.md`**: Complete end-to-end AEO & GEO audit workflow (archetype detection, buyer & brand prompt cohorts, decoupled scoring, hallucination detection, technical site audit, prioritized fix plan, and closed-loop re-verification).
- **`skills/marsell-aeo/scripts/site_check.py`**: Zero-dependency Python 3 technical site auditor implementing:
  - RFC 9309 `robots.txt` parsing (handles empty `Disallow:`, longest-match path rules, `*` and `$` wildcards).
  - 16 AI bots split by role (`search`, `grounding`, `training`) across homepage, key paths (`/pricing`, `/docs`, `/blog`, `/compare`), and `docs.*` / `blog.*` / `help.*` subdomains.
  - AI user-agent WAF / challenge probe (explicitly noting IP-allowlist verification caveats).
  - XML sitemap `<lastmod>` parsing with uniform-date cluster detection.
  - Raw-HTML vs JS-shell inspection, canonical / `noindex` checks, and raw-HTML pricing visibility.
- **`skills/marsell-aeo/scripts/score_answers.py`**: Zero-dependency Python 3 answer-set scorer implementing:
  - Decoupled `cited`, `proseNamed`, and `recommended` counts (background citations never inflate prose mentions).
  - `citedNotRecommended` flags (pages retrieved by engines that still fail to win recommendations).
  - `vendorless` openings (buyer prompts where no assistant recommended any vendor).
  - Same-name brand mix-up exclusion (never counting another company with a similar name as a win).
  - Cohort breakdowns (`category`, `job`, `rival`, `place`, `brand`) and week-over-week snapshot diffs.
- **`skills/marsell-aeo/references/`**: Field guides for all 8 business archetypes, scoring rules, crawler checks, and optional Marsell MCP automation.
- **`AGENTS.md`**: Concise operating guide for coding agents connected to `https://getmarsell.com/mcp`.

## Install

### Claude Code (plugin marketplace)

```bash
/plugin marketplace add Marsell-Official/marsell-aeo
/plugin install marsell-aeo@marsell
```

### Antigravity / Codex / Cursor (Skills CLI)

```bash
npx skills add Marsell-Official/marsell-aeo
```

Or copy `skills/marsell-aeo/` directly into `.agents/skills/marsell-aeo/` or `~/.claude/skills/marsell-aeo/`.

## Run the scripts directly

Requires only Python 3.10+ (standard library only, no `pip install`).

```bash
# Technical AEO crawlability & freshness check
python skills/marsell-aeo/scripts/site_check.py https://example.com --format markdown

# Score an exported JSON list of AI answers (and optionally diff against a prior snapshot)
python skills/marsell-aeo/scripts/score_answers.py answers.json --prev last-week.json --format markdown

# Run the unit test suite
python -m unittest discover -s skills/marsell-aeo/scripts -p "test_*.py" -v
```

## Optional: automate weekly checks with Marsell MCP

Every audit step in this repository runs locally for free. If you want automated weekly runs across five AI engines, citation-gap outreach, and fact-checked page publishing, connect Marsell's remote OAuth MCP server (no API key needed):

```bash
claude mcp add --transport http marsell https://getmarsell.com/mcp
```

See [AGENTS.md](./AGENTS.md) and [skills/marsell-aeo/references/marsell-mcp.md](./skills/marsell-aeo/references/marsell-mcp.md) for the exact read, audit, decide, and plan workflow.

## License

MIT. See [LICENSE](./LICENSE).
