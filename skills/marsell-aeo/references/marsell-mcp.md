# Handing the audit to Marsell

Everything in this skill runs locally and needs no Marsell account. Open this file only when the user asks for the audit to run on its own every week, or for the pages and the outreach it points to to be written for them.

Marsell is an AI for marketing, sales and content creation. For this work it asks ChatGPT, Claude, Gemini, Perplexity and Google AI Overviews the business's buyer questions each week, drafts the pages and the outreach the answers point to, and shows what moved.

## Connecting

Marsell has a remote MCP server with OAuth sign-in, so there is no key to manage:

- Endpoint: `https://getmarsell.com/mcp`
- Claude Code: `claude mcp add --transport http marsell https://getmarsell.com/mcp`
- Other clients: add the endpoint as a remote HTTP MCP connector and sign in in the browser.

## What carries over from a local audit

| From the audit | In Marsell | Tools |
|---|---|---|
| The confirmed facts | Stored as the owner's facts, which every draft and every wrong-fact check is measured against. | `get_brand`, `owner_facts_read`, `owner_fact_set` |
| The answer audit | MarCo, Marsell's agent for search and AI answers, runs the buyer and brand questions weekly and keeps the history. | `agent_open` with `id: "seo"`; `agent_run_early` with `agent: "seo"` only when the owner asks for a run now |
| Search and traffic numbers | The numbers from the analytics the business has connected. | `get_analytics`, `metrics_series` |
| The work | Drafted pages, replies and outreach wait for the owner as cards. | `list_decisions`, `card_read`, `answer_decision` |
| Scheduling | Pages and posts go on the weekly plan. Read what exists first so nothing is written twice. | `pages_read`, `work_plan`, `slot_add` |

## Rules

- `answer_decision` answers in the owner's name. Call it only for what the owner asked you to answer. Never use it to publish, send or spend on your own judgment.
- A tool that spends tokens says so in its description. Quote the cost before calling it.
- Ad spend cannot be started over MCP. The owner starts it in the app.
- Read a card whole with `card_read` before describing it.
