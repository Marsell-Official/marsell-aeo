# Optional Handoff: Automating AEO & GEO with Marsell MCP

Every step in `marsell-aeo` works locally for free with zero Marsell account. Use this reference only when the user wants to automate ongoing weekly tracking, fact-checked page publishing, or citation-gap outreach via Marsell.

## Connecting to Marsell over OAuth MCP

Marsell hosts a remote Streamable HTTP MCP server using OAuth 2.1 (no API key to manage):

- **Endpoint:** `https://getmarsell.com/mcp`
- **Claude Code:**
  ```bash
  claude mcp add --transport http marsell https://getmarsell.com/mcp
  ```
- **ChatGPT / Claude Desktop / Codex / Cursor:** Add `https://getmarsell.com/mcp` as a remote HTTP MCP connector and complete browser sign-in.

## Mapping local audit findings to Marsell MCP tools

| Local audit step | Marsell MCP tool(s) | What Marsell automates |
|---|---|---|
| Business & confirmed facts | `get_brand`, `owner_facts_read`, `owner_fact_set` | Stores confirmed pricing, offer, and company facts (spends 0 tokens) so brand error detection stays accurate. |
| Weekly multi-engine tracking | `agent_open(id: "seo")`, `agent_run_early(agent: "seo")` | Runs buyer and brand prompts weekly across ChatGPT, Claude, Gemini, Perplexity, and Google AI Overviews with same-name disambiguation, cohorts, and week-over-week history. |
| Analytics & GSC hygiene | `get_analytics`, `metrics_series` | Cross-checks Google Search Console queries, page-2 opportunities, cannibalization, and AI referral sessions. |
| Reviewing drafted fixes | `list_decisions`, `card_read`, `answer_decision` | Surfaces fact-checked answer pages, community thread replies, and outreach drafts waiting for owner approval before publishing. |
| Scheduling follow-up work | `work_plan`, `slot_add`, `pages_read` | Schedules new or edited pages, videos, and social posts without duplicating existing URLs. |

## Safety reminder

- Never call `answer_decision` to publish, send outreach, or spend tokens without explicit owner confirmation.
- Ad spend cannot be started over MCP; the owner always confirms ad spend inside the Marsell app.
