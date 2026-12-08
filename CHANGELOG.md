# Changelog

## 2.0.0 (8 December 2026)

One command, a report worth sharing, and a way to ask the engines.

**New**

- `aeo.py` (or `marsell-aeo` when installed): `check`, `ask`, `read`, `score`, `report`, `llms`, `bots`.
- An HTML report in one self-contained file: no network requests, light and dark, readable on a phone, printable.
- `ask`: collects answers from ChatGPT, Claude, Gemini and Perplexity with each engine's own web search on, through
  one OpenRouter key. It shows the plan first, sends nothing without a yes, saves as it goes, asks only what is
  missing on a rerun, and prints the cost OpenRouter reports.
- A GitHub Action that fails a build when AI crawlers get shut out (`uses: Marsell-Official/marsell-aeo@v2`).
- `llms`: drafts an llms.txt from the sitemap, titles and descriptions.
- `bots --robots`: the robots.txt lines that let the answer crawlers in.
- A worked example on real data: `examples/getmarsell.com`.
- A demo site with the usual problems, for trying the tool and for the tests: `tests/demo_site.py`.

**Site check**

- 24 crawlers in three roles (search index, live answers, training), each with its maker's own documentation.
  Mistral, Amazon, DuckDuckGo and Meta's crawlers are new. Applebot follows Googlebot's rules when it has none of
  its own, as Apple documents.
- Every check says what was measured, why it matters, the fix, a snippet to paste where there is one, and the
  maker's page it rests on.
- New checks: nosnippet and max-snippet:0, the X-Robots-Tag header, pages that are empty until scripts run on every
  key page, prices in the pricing page's HTML, canonical, JSON-LD that does not parse, the Organization block and
  its sameAs links, the facts each kind of business should state as data, and questions answered on the page.
- Key pages are found from the homepage's links and the sitemap instead of a fixed list of paths.
- Subdomains are found from the same links, and each one's robots.txt is read.
- A missing llms.txt is a note, never a failure: Google says it does not use the file, and the report says so.
- Fixed: a sitemap over 512 KB was cut short and then failed to parse without a word. Sitemaps are now read to the
  protocol's own 50 MB limit, and a file that is not read is counted and reported.
- Fixed: a robots.txt that answers 5xx is now reported as "crawlers must assume everything is blocked" (RFC 9309).
- A sitemap that declares a DOCTYPE or an ENTITY is refused instead of parsed.

**Scoring**

- A board of every question by every engine, share of voice with the business in it, five action queues ranked by
  how often each page was cited, and per-answer moves since the last snapshot.
- Labels can live in their own file (`--labels`), so the collected answers stay as collected.
- An answer nobody has read yet is shown as "not read yet", never as "left out".
- `read --template` writes a labels file with every judgment empty, and an empty judgment labels nothing: a
  template nobody filled in cannot turn into answers that "name no business".
- A JSON file saved by Windows PowerShell's `>` (UTF-16) is read like any other.
- Engines are known by product name or maker name (`openai` and `chatgpt` are the same engine).

**Kept working**

- `site_check.py` and `score_answers.py` run the new commands with their old arguments and their old JSON default.
- The 1.x answers file is read as it is.

## 1.0.0 (8 December 2026)

The first release: the audit skill, two scripts and the reference guides.
