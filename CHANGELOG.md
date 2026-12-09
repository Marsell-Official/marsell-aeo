# Changelog

## 2.2.2 (9 December 2026)

- On a site with more sitemap files than the check reads, the sitemap line says "this check reads 10 at most" in
  place of a hint to raise `--max-sitemaps`. The report is also shown on hosted pages, where there is no flag to raise.
  The flag itself is unchanged.

## 2.2.1 (9 December 2026)

A site that turns the check away is no longer said to have no robots.txt.

- **Refused is not missing.** Many sites refuse a server's address: a hosted check, a CI runner. When the homepage
  did not answer and robots.txt or the sitemap was refused with it, the check used to read the refusal as "no
  robots.txt, so every crawler is allowed" and "no sitemap found". It now says each could not be read, and says
  nothing about a pricing page or an llms.txt it never got to look for. What the site still gave is checked as
  before: a robots.txt that was read is judged crawler by crawler. A site that answers keeps the rule from RFC 9309
  that a robots.txt answering 403 allows everything.
- **The verdict says how much was checked.** "The homepage did not answer, so only part of the site could be
  checked" when something was read, and "nothing could be checked" only when nothing was.
- **No table of crawlers from rules nobody read.** When robots.txt was not read, the reports say so in place of the
  crawler table, which used to show every crawler as allowed. The JSON report says it as `robots.known`.
- The firewall finding says its requests came from the computer that ran the check, which is not always your own.

## 2.2.0 (9 December 2026)

The check can run on a server, for sites other people name.

- **`--public-only`.** A check opens the address it is given and the addresses that site names itself: a redirect,
  a sitemap, a subdomain. With this flag every request goes only to an address on the public internet, on port 80
  or 443, each hop of a redirect included, and the connection is made to the very address that was checked. No saved
  check is read from a file and no proxy from the environment is used. A site that is refused exits with status 3
  and says why, and nothing is sent to it. On `check`, `compare`, `track`, `diff`, `badge` and `llms`.
  `MARSELL_AEO_PUBLIC_ONLY=1` in the environment turns it on for every command.
- **The tool's own weekly run.** [`aeo/`](https://github.com/Marsell-Official/marsell-aeo/tree/main/aeo) in this
  repository is kept by the `track` action, as the README gives it: getmarsell.com, checked each Monday.

## 2.1.0 (9 December 2026)

The check keeps running after the first report, and the tool is on PyPI.

- **`uvx marsell-aeo check yoursite.com`.** The tool is published on PyPI, so it also installs with
  `pip install marsell-aeo`. Each GitHub release publishes itself, with no key stored anywhere.
- **`compare`: your site beside the rivals you name.** The same crawl check of every site, on one page: where
  the others are ahead of you, with the fix for each, where you are ahead, what no site there gets right, then every
  check and every AI crawler, site by site. A site that did not answer is shown as not read, never as clean.
- **`track`: what moved, week by week.** Each run is kept in a folder under its date, beside a page that says what
  changed since the run before, the latest report and a badge. With `--ask` it also asks the engines your questions
  and says how recommended, named and cited moved. The `Marsell-Official/marsell-aeo/track@v2` action runs it on a
  schedule and commits the folder to your repository.
- **A comment on the pull request.** With `comment: true`, the Action says on the pull request which AI crawlers
  the change shuts out and which problems it adds, each with the fix. With `base-url` it checks the live site in the
  same run and reports only what the change did. One comment, rewritten on each push, and nothing is posted while
  there is nothing to report.
- **`badge`.** A small SVG that says whether AI engines can read the site, for a README or a footer, and the same
  as JSON for a shields.io endpoint badge.
- **`label`: a model reads the answers.** For a run with nobody in it. Each answer is read by a model on your
  OpenRouter key, one paid call an answer, after the plan is shown and you say yes. Every label names the model
  that wrote it, and the report says how many answers a model read. A reply that is not the labels asked for leaves
  the answer unread.
- **`diff`.** What changed between two saved checks: new problems, fixed ones, and each crawler shut out or let
  back in. `--fail-on` fails a build on what the change added, not on what was already there.
- **`--ignore <check>`** on every command that checks, and `ignore:` in the Action, for a problem that is there on
  purpose, such as a preview host that marks every page `noindex`. The check is still shown, as a note.

## 2.0.3 (9 December 2026)

What timing the crawl check on 24 real sites showed.

- The check stopped with an error on a site whose robots.txt names its sitemap by a path (`Sitemap: /sitemap.xml`).
  The sitemap is now read from the robots file's own host, and the check says the line is not a full address,
  which is the only form Google reads there. `llms` reads the same sitemap.
- An address the checked site gives (a Sitemap line, a sitemap index, a link) is opened only when it is a web
  address. Anything else, a file path included, is answered "not a web address" and never opened.
- A site with very large sitemap files took over a gigabyte of memory. Sitemaps are still downloaded together, but
  now unpacked and read one at a time, entry by entry. The same site takes less than a fifth of that.
- A compressed body is unpacked up to 50 MB, the sitemap protocol's limit for one file, and no further. Before, a
  small download was unpacked whole, whatever size it claimed.
- The first requests of a check each loaded the certificate store. It is loaded once. On Windows a check of a
  small site now uses about a third of the processor time.
- A sitemap that starts with a byte-order mark is read. Before, it was called invalid.
- `llms` no longer slows to a crawl on a site that lists hundreds of thousands of pages.

## 2.0.2 (9 December 2026)

- On a phone, the report's headline broke a long address in the middle of a word. Its size now follows the
  address's length, so an address of ordinary length stays on one line, and a longer one breaks before a dot.
- The failing example's report named the local address the demo site was served from (`127.0.0.1:8765`). It now
  names a made-up one, `northsidecoffee.example`, and `python examples/demo-site/make.py` makes the example in one step.

## 2.0.1 (9 December 2026)

What the first run of `ask` against the real OpenRouter showed. All four engines answered; these are the things
it got wrong or left unsaid.

- An answer that ran on your own provider key (set up in OpenRouter's settings) was counted as costing $0. Its cost
  is now OpenRouter's fee and the provider's price together, and the total says how many answers were billed that way.
- Every answer was recorded as searched. Web search is on for every call, and the engine decides whether to use it:
  an answer with no sources and no search reported is now recorded as `"searched": false`, `ask` says how many there
  were, and the report says it by engine.
- Gemini cites Google redirect links, whose address names Google and not the page. `ask` now replaces each with the
  page it leads to (one request to Google, the page itself is never loaded). One that cannot be followed, or was
  pasted in, is counted for the site its title names, so a Gemini citation of your site counts as cited.
- ChatGPT adds `utm_source=openai` to every page it cites. Tracking tags are now ignored, so a page cited by two
  engines is one page in the list of pages cited instead of you.
- A page an answer points at twice is counted once for that answer.
- Businesses named in the same number of answers were listed in an order that changed from run to run. They are
  now listed by name.
- The plan says "1 question", not "1 questions".
- The crawl check now finds the sitemap of a site that lives in a folder of its host, such as a GitHub Pages
  project site, which cannot publish one at the host's root.
- The example reports are now live pages: https://marsell-official.github.io/marsell-aeo/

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
