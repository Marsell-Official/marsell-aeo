# Marsell MCP Operating Guide for AI Agents

This guide describes how coding and marketing agents (Claude Code, Antigravity, Codex, Cursor, OpenCode) connect to Marsell over MCP to inspect AEO/GEO visibility, review waiting work, and plan fixes safely.

## Connection

- **Endpoint:** `https://getmarsell.com/mcp`
- **Transport:** Streamable HTTP with OAuth 2.1 sign-in (no static API key required).
- **Claude Code:**
  ```bash
  claude mcp add --transport http marsell https://getmarsell.com/mcp
  ```

## Recommended Read -> Audit -> Plan Loop

1. **Discover projects and state**
   - Call `list_projects` to pick the active `brandId` (or omit when only one project exists).
   - Call `get_overview` to inspect the current goal, weekly plan, active agents, and token balance.
   - Call `get_brand` and `owner_facts_read` before drafting any copy or evaluating AI brand hallucinations, so every check uses the business's confirmed facts.
2. **Inspect MarCo (SEO / AEO / GEO agent)**
   - Call `agent_open` with `id: "seo"` to read the latest buyer and brand prompt results, cited listicles and press stories, share of voice, and readiness findings.
   - Use `get_analytics` and `metrics_series` to cross-check Google Search Console queries, AI referral traffic, and page-2 opportunities.
   - Call `agent_run_early` with `agent: "seo"` only when the owner asks to refresh checks immediately.
3. **Review waiting items before creating new ones**
   - Call `list_decisions` to see drafted answer pages, community replies, and outreach waiting for approval.
   - Call `card_read` to inspect the full content of a card before asking the owner or calling `answer_decision`.
   - Never approve spending, publishing, or outreach on the owner's behalf without explicit instruction.
4. **Plan and execute fixes**
   - Call `work_plan`, `slot_add`, `slot_move`, or `slot_drop` to schedule pages, videos, or posts in the weekly calendar.
   - Call `pages_read` to check existing landing or answer pages before drafting new ones, avoiding keyword cannibalization.
   - Call `learning_write` when a completed AEO fix produces a measurable shift on the next weekly check.

## Guardrails

- Paid ad spend never starts from MCP; an agent can prepare campaigns, while spend starts only when the owner clicks Start in Marsell.
- Brand setup (`fill_setup`, `set_offer`, `add_products`, `owner_fact_set`) spends zero Marsell tokens.
- Always distinguish **cited** (URL listed), **named** (brand written in answer prose), and **recommended** (actively put forward for the buyer) when reporting AEO results.
