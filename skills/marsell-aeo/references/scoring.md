# AEO & GEO Scoring Rules

Good AEO reporting avoids vanity percentages that hide real gaps. Apply these six scoring rules on every audit and every follow-up snapshot.

## 1. Decouple `cited`, `proseNamed`, and `recommended`

Never collapse citations and recommendations into a single binary "mentioned" score:

- **`cited`**: Your domain (or an owned subdomain) appears in the engine's citation list or inline links.
- **`proseNamed`**: Your brand name is explicitly written in the answer prose referring to your business (not a silent background source that never appeared in the text).
- **`recommended`**: The assistant actively puts your business forward as a choice for the buyer's question (not merely mentioning you in a caveat, comparison footnote, or warning).

## 2. Track `citedNotRecommended` as a separate high-leverage bucket

When an answer has `cited == true` or `proseNamed == true` while `recommended == false` on a buyer prompt, the engine already discovered your page and still picked someone else. That is one of the fastest wins in AEO: edit and strengthen the cited page in place (clear positioning, plain pricing, primary proof, direct comparisons) instead of publishing another competing post.

## 3. Exclude empty Google AI Overview checks from the answer denominator

Google does not trigger an AI Overview on every query. If an engine check returns no answer (`noanswer` / empty text):
- Exclude it from `answers` (the buyer visibility denominator).
- Report AIO trigger rate separately as `aioShown / aioChecked` so you never misread "Google did not render an AI Overview" as "Google recommended a rival instead of us."

## 4. Never count same-name lookalikes as wins

Many brands share names with unrelated businesses (for example, a software tool sharing a name with a fashion label or local shop). Whenever an answer talks about another business with the same or similar name:
- Mark `otherBrandMixup` with the other entity's name.
- Set `cited = false`, `proseNamed = false`, `recommended = false` for that answer.
- Surface a dedicated brand-disambiguation warning listing the affected prompts and engines.

## 5. Never blend direct brand prompts into buyer visibility

Always separate:
- **Buyer prompts** (`category`, `job`, `rival`, `place`): Measure market discovery and share of voice.
- **Direct brand prompts** (`brand`, e.g. "What is X?", "Is X legit?", "X pricing"): Measure brand accuracy, trust, and hallucination rate. An answer naming your brand on "What is `<brand>`?" is never a discovery win.

## 6. Track cohorts, vendorless openings, and week-over-week diffs

- **Cohorts:** Break buyer metrics down by `category`, `job`, `rival`, and `place` so strong performance on niche job prompts never hides 0% visibility in core category queries.
- **Vendorless openings (`vacancy`):** Flag buyer prompts where `rivals == []` and `recommended == false` on real answered runs (the assistant asked clarifying questions or gave generic definitions without naming any company). These are open slots where a single strong, fact-dense page can claim the answer quickly.
- **Provenance & diffs:** Store `model`, `surface` (`api` | `serp` | `app`), `locale`, and `checkedAt` on every run, and compare only against identical prompt IDs week over week (`score_answers.py --prev prior.json`).
