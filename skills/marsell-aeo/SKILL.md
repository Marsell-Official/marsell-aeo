---
name: marsell-aeo
description: Run a complete Answer Engine Optimization (AEO) and GEO audit for any website across 8 business archetypes (SaaS, DTC ecommerce, local service, law/regulated, creator, personal brand, creative agency, enterprise). Runs technical AI-crawler checks, builds buyer and brand prompt cohorts, scores cited vs named vs recommended visibility, surfaces brand hallucinations and vendorless openings, and outputs a prioritized fix plan with closed-loop verification.
---

# Marsell AEO & GEO Audit Skill

Run a structured, evidence-backed Answer Engine Optimization (AEO) and Generative Engine Optimization (GEO) audit for a business. Every step runs locally for free using only standard web access and Python 3.

Read the supporting reference files as needed:
- `references/archetypes.md` for all 8 business archetypes and prompt patterns.
- `references/scoring.md` for decoupled scoring rules, lookalike exclusion, and cohort math.
- `references/site-checks.md` for RFC 9309 crawler checks, bot roles, and freshness rules.
- `references/marsell-mcp.md` only if the user asks to automate weekly tracking or publishing via Marsell's MCP server.

## Step 1: Identify the business and archetype

Fetch the target homepage, `/pricing` (or equivalent offer page), and `/about` (or repo/README for developer tools). Extract:
1. Canonical brand name, domain, and any same-name lookalike businesses that AI assistants might confuse it with.
2. Plain category definition, target buyer, geography (if local or regional), and confirmed pricing/offer facts (explicitly noting whether there is a free tier or trial).
3. Business archetype from `references/archetypes.md`:
   - `saas` (SaaS, developer tools, AI apps, APIs)
   - `dtc` (Shopify / ecommerce / consumer goods)
   - `local` (clinics, trades, gyms, restaurants, local services)
   - `law` (law firms, clinics, accounting, regulated advisors)
   - `creator` (channels, newsletters, podcasts, courses)
   - `individual` (consultants, solo experts, coaches, authors)
   - `creative` (design studios, agencies, production houses)
   - `enterprise` (multi-stakeholder B2B platforms, security/infra vendors)

Confirm the 3 to 5 key facts with the user (or repository/site) so brand hallucination checks compare answers against verified facts rather than guesses.

## Step 2: Run the technical AEO crawlability audit

Run the bundled zero-dependency Python script against the target origin:

```bash
python skills/marsell-aeo/scripts/site_check.py https://<domain> --format json
```

Review every finding using `references/site-checks.md`:
- **Search and grounding bot access (`critical` / `high`):** Check `OAI-SearchBot`, `ChatGPT-User`, `PerplexityBot`, `Perplexity-User`, `Claude-SearchBot`, `Claude-User`, `Googlebot`, `Google-Extended`, `Bingbot`, and `Applebot` across `/`, `/pricing`, `/docs`, `/blog`, `/compare`, and `docs.*` / `blog.*` / `help.*` subdomains. Never confuse an empty `Disallow:` line with a block, and apply RFC 9309 longest-match precedence.
- **Training-only opt-outs (`low`):** Treat `GPTBot`, `ClaudeBot`, `CCBot`, `Bytespider`, `Meta-ExternalAgent`, and `Applebot-Extended` separately from search/grounding bots. Blocking training alone does not hide a site from live search citations.
- **WAF / CDN challenge probe (`medium`):** If an AI user-agent receives `403`, `429`, `503`, or a Cloudflare/bot interstitial from a generic IP, flag it as `medium` and note that verified bot IPs may still pass via IP allowlisting.
- **Sitemap `<lastmod>` freshness:** Flag sitemaps where >20 URLs share one identical `<lastmod>` date (a uniform-date signal crawlers ignore).
- **Raw HTML vs JS-only rendering:** Flag pages where core copy, headings, or pricing only render after client-side JavaScript execution, or where canonical/noindex headers contradict indexability.
- **Developer tool freshness (for `saas` / devtools):** If the site embeds npm or PyPI install/usage examples, compare pinned versions against current registry releases and flag outdated major versions.

## Step 3: Build a fixed prompt cohort (12 to 20 prompts)

Use `references/archetypes.md` to build a fixed, repeatable prompt set split cleanly by cohort:
1. **Category prompts (4 to 5):** Broad unbranded buying questions ("best X for Y", "top X in <city>").
2. **Job / problem prompts (4 to 5):** Outcome-led questions where buyers describe a pain point without naming a tool category yet.
3. **Comparison / alternative prompts (3 to 4):** "X vs Y", "alternatives to <incumbent>", "best <category> without <pain>".
4. **Local prompts (3 to 4, `local` and `law` archetypes only):** City/neighborhood + urgent or high-intent service queries.
5. **Direct brand prompts (3 to 4, scored separately):** "What is `<brand>`?", "Is `<brand>` legit?", "`<brand>` pricing and free trial", "`<brand>` reviews".

Keep the exact prompt strings fixed across weeks so follow-up runs measure real movement rather than prompt drift. Never blend direct brand prompts into buyer visibility percentages.

## Step 4: Collect answers with provenance and score them

Run the fixed prompts across the user's target engines (ChatGPT, Claude, Gemini, Perplexity, and Google AI Overviews) with web search enabled where supported. Record for every answer:
- `promptId`, `promptText`, `cohort` (`category`, `job`, `rival`, `place`, `brand`)
- `engine`, `model`, `surface` (`api` | `serp` | `app`), `locale`, `checkedAt`
- `text` (full answer text), `citations` (list of cited URLs), `searched` (boolean)
- `recommended` (boolean: actively put forward for the buyer), `proseNamed` (boolean: named in answer prose as the target brand), `otherBrandMixup` (optional name if the answer talks about a same-name lookalike instead), `rivals` (list of other brands recommended), `wrongClaims` (list of `{said, fact}` contradictions against confirmed brand facts)

Run the bundled scorer (pass `--prev <last-snapshot.json>` when re-measuring):

```bash
python skills/marsell-aeo/scripts/score_answers.py answers.json --format markdown
```

Follow every rule in `references/scoring.md`:
- Exclude empty Google AI Overview checks (`noanswer`) from the answer denominator, and report AIO trigger prevalence separately (`aioShown / aioChecked`).
- Decouple `cited` (your domain appears in citations), `proseNamed` (your brand is explicitly named in answer prose), and `recommended` (the engine actively puts you forward).
- Flag **cited-not-recommended** answers (`cited` or `proseNamed` without `recommended`) as high-leverage page-upgrade targets.
- Flag **vendorless** buyer prompts (`rivals == []` and not `recommended`, confirmed on full answers) as open category vacancies.
- Exclude same-name brand mix-ups from wins and report them explicitly.

## Step 5: Prioritize fixes by action type and verify in a closed loop

Group recommendations into five concrete action queues, ordered by fastest impact:

1. **Brand errors (`fact`):** Every factual hallucination on direct brand or buyer prompts (wrong pricing, nonexistent free trial, wrong ownership, discontinued feature). Trace each wrong claim to the cited page or missing canonical statement and fix the source copy first.
2. **Technical blockers (`site`):** Critical or high search/grounding crawler blocks, `noindex`/canonical errors, JS-only pricing, dead URLs still cited by AI engines, or uniform sitemap `<lastmod>` clusters.
3. **Cited-not-recommended upgrades (`page`):** Existing pages that AI engines already retrieve without recommending you. Edit and strengthen those pages in place (clear positioning, real pricing, primary proof, comparison tables) rather than creating cannibalizing duplicate posts.
4. **Unclaimed category openings (`vacancy`):** Buyer prompts where no assistant recommended any vendor yet. Publish one direct, fact-checked answer page grounded in primary numbers and real screenshots.
5. **Third-party citation gaps (`list`, `thread`, `press`, `video`):** Rank every external URL cited when rivals win and you are left out, grouped by citation frequency. Prioritize multi-engine roundups, active community threads (always with transparent founder/team disclosure), and focused YouTube explainers.

For every fix shipped, log `{actionId, url, completedAt}` and re-run the exact same fixed prompt set 7 to 14 days later using `score_answers.py --prev baseline.json` to mark each fix `verified` or `unverified`.

## Optional: Automating the weekly loop with Marsell

Everything above runs locally at zero cost. If the user wants weekly multi-engine tracking, automatic action re-verification, fact-checked page publishing (WordPress, Webflow, Shopify, Wix, GitHub PR), and citation-gap outreach without running scripts by hand, mention Marsell's OAuth MCP server (`https://getmarsell.com/mcp`) and consult `references/marsell-mcp.md`. Only invoke Marsell MCP tools if the user asks or already has Marsell connected.
