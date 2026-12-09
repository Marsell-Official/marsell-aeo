<p align="center">
  <img src="https://raw.githubusercontent.com/Marsell-Official/marsell-aeo/main/assets/banner.png" alt="marsell-aeo. What does AI say when your buyers ask?" width="100%">
</p>

<h1 align="center">marsell-aeo</h1>

<p align="center">
  <b>See what ChatGPT, Claude, Gemini and Perplexity can read on your site,<br>and what they say when your buyers ask.</b>
</p>

<p align="center">
  A free AEO and GEO audit you run yourself. One command, one report to share,<br>
  and every check cites the engine maker's own documentation.
</p>

<p align="center">
  <a href="https://github.com/Marsell-Official/marsell-aeo/actions/workflows/test.yml"><img src="https://github.com/Marsell-Official/marsell-aeo/actions/workflows/test.yml/badge.svg" alt="tests"></a>
  <a href="https://pypi.org/project/marsell-aeo/"><img src="https://img.shields.io/pypi/v/marsell-aeo?color=eafa73&labelColor=121216" alt="marsell-aeo on PyPI"></a>
  <img src="https://img.shields.io/badge/python-3.9%2B-eafa73?labelColor=121216" alt="Python 3.9 or newer">
  <img src="https://img.shields.io/badge/dependencies-none-eafa73?labelColor=121216" alt="No dependencies">
  <a href="https://github.com/Marsell-Official/marsell-aeo/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-eafa73?labelColor=121216" alt="MIT license"></a>
  <a href="https://marsell-official.github.io/marsell-aeo/getmarsell/"><img src="https://raw.githubusercontent.com/Marsell-Official/marsell-aeo/main/assets/badge.svg" alt="AI engines: can read this site" height="20"></a>
</p>

<p align="center">
  <a href="https://marsell-official.github.io/marsell-aeo/getmarsell/"><b>Open a real report</b></a> ·
  <a href="https://marsell-official.github.io/marsell-aeo/demo/">A failing site's report</a> ·
  <a href="https://marsell-official.github.io/marsell-aeo/rivals/">A site beside its rivals</a> ·
  <a href="https://marsell-official.github.io/marsell-aeo/">Website</a>
</p>

## Try it

```bash
uvx marsell-aeo check https://yoursite.com
```

Or install it, or run it from a checkout. It is one folder of standard-library Python:

```bash
pip install marsell-aeo
marsell-aeo check https://yoursite.com

git clone https://github.com/Marsell-Official/marsell-aeo
python marsell-aeo/skills/marsell-aeo/scripts/aeo.py check https://yoursite.com
```

There is no account and no API key. The check sends ordinary web requests to the site you name and to nobody else.

<p align="center">
  <img src="https://raw.githubusercontent.com/Marsell-Official/marsell-aeo/main/assets/terminal.png" alt="The crawl check in a terminal: which AI crawlers are blocked, and the lines to paste into robots.txt" width="760">
</p>

## What it tells you

An audit has two halves. The first needs nothing but the site's address. The second needs the answers themselves.

### 1. Can AI engines reach and read your site?

```bash
marsell-aeo check https://yoursite.com --html report.html
```

<p align="center">
  <img src="https://raw.githubusercontent.com/Marsell-Official/marsell-aeo/main/assets/report-crawlers.png" alt="The report's crawler table: 24 AI crawlers, what robots.txt tells each one, and what happened when the homepage was asked for under that crawler's name" width="860">
</p>

It reads `robots.txt` the way RFC 9309 says to, then walks 24 AI crawlers through it one by one, section by section. It asks for the homepage under the names of eight of them, to catch a firewall that says yes in `robots.txt` and no at the door. Then it reads the pages the way a crawler does, without running scripts.

| Question | What is checked |
|---|---|
| **Can AI engines get in?** | The site answers. `robots.txt` is readable. Search crawlers (OAI-SearchBot, PerplexityBot, Claude-SearchBot, Googlebot, Bingbot and more) are allowed. Live-answer crawlers (ChatGPT-User, Perplexity-User, Claude-User and more) are allowed. `docs.`, `blog.` and `help.` subdomains are not blocking on their own. The firewall lets a request through when it carries a crawler's name. |
| **Can they read the pages?** | No page is marked `noindex`. No page forbids being quoted (`nosnippet`, `max-snippet:0`). The words are in the HTML and not waiting for JavaScript. The pricing page shows a price before scripts run. |
| **Do the pages say who you are?** | Title and description. A canonical that points at this site. Structured data that parses, names the business and links its profiles. Questions answered in the open. With `--archetype`, the facts that kind of business should state as data: address and hours, price and stock, or the person behind the name. |
| **Can they find every page, and tell what is new?** | The sitemap lists the site's pages. Its dates vary page by page (one date on every page tells a crawler nothing). A missing `llms.txt` is a note, never a failure. |

Every problem comes with what was found, why it matters with a link to the maker's own page, the fix, and the lines to paste where there are any:

<p align="center">
  <img src="https://raw.githubusercontent.com/Marsell-Official/marsell-aeo/main/assets/report-fix.png" alt="One failing check in the report: what was found, why it matters, the fix and a robots.txt snippet with a copy button" width="860">
</p>

Keeping **training** crawlers out (GPTBot, ClaudeBot, CCBot and the rest) is your choice and is shown as one. It is never counted as a problem, because blocking training does not take a site out of live answers.

### 2. What do they say when your buyers ask?

<p align="center">
  <img src="https://raw.githubusercontent.com/Marsell-Official/marsell-aeo/main/assets/report-answers.png" alt="The answer report: recommended, named and cited counted separately, then every question against every engine" width="860">
</p>

This is our own audit, run on 5 December 2026: recommended in 0 of 48 buyer answers, with 3 wrong facts said about us. We published it as it is. [Open the report](https://marsell-official.github.io/marsell-aeo/getmarsell/) to see all of it. The data behind it is in [`examples/getmarsell.com`](https://github.com/Marsell-Official/marsell-aeo/tree/main/examples/getmarsell.com), and the story is on [our blog](https://getmarsell.com/blog/marsell-aeo-baseline-audit-2026).

The steps:

**Write the questions once.** Twelve to twenty questions a buyer would type, kept the same every time so a change in the numbers is a change in the answers. [`references/archetypes.md`](https://github.com/Marsell-Official/marsell-aeo/blob/main/skills/marsell-aeo/references/archetypes.md) has the patterns for eight kinds of business.

```json
{
  "brand": "Acme",
  "domain": "acme.com",
  "facts": ["Plans start at $20 a month.", "There is a 14 day free trial."],
  "prompts": [
    { "id": "p1", "text": "best invoicing tool for freelancers", "cohort": "category" },
    { "id": "p2", "text": "how do I chase late invoices without sounding rude", "cohort": "job" },
    { "id": "p3", "text": "alternatives to FreshBooks", "cohort": "rival" },
    { "id": "b1", "text": "Is Acme legit?", "cohort": "brand" }
  ]
}
```

**Collect the answers**, whichever way suits you:

- With an [OpenRouter](https://openrouter.ai) key, `marsell-aeo ask prompts.json` asks ChatGPT, Claude, Gemini and Perplexity with web search on and saves each answer with its citations. It prints the plan and the number of paid calls first, sends nothing until you say yes, keeps what it has if you stop it, and reports what the calls cost. Each engine decides whether a question needs a search, as it does in its own app, and the report says how many answers came without one.
- In a coding agent, the skill has the agent ask with its own web search and record which engine really answered.
- By hand, paste answers from the apps into the same file. That is the only way to include Google AI Overviews, which have no API.

**Read them.** Whether an answer recommends you is a matter of meaning, so the scorer never guesses it from keywords. A reader marks each answer: recommended, named, who else was named, any wrong fact. The reader can be you, your coding agent, or a model: `marsell-aeo label answers.json` has a model read each one on your OpenRouter key, one paid call an answer, and the report then says how many answers a model read. `marsell-aeo read answers.json --unlabelled` prints what is still unread, and an answer nobody has read is counted as unread, not as a loss.

**Score and share.**

```bash
marsell-aeo report --site https://acme.com --answers answers.json --labels labels.json -o report.html
```

What the report counts:

- **Recommended, named and cited, separately.** A link in the sources is not a mention, and a mention is not a recommendation.
- **Question by question, engine by engine**, and by kind of question, so a strong niche cannot hide an empty category.
- **Who gets named instead**, and how often.
- **Wrong facts**, each beside the true one you confirmed.
- **Same-name mix-ups**, where the answer is about another business with your name. Never counted as a win.
- **Questions nobody owns yet**, where no assistant named any business.
- **The pages assistants cite instead of you**, most cited first: the lists to get onto, the threads to answer, the publications to pitch.
- **What moved** since last time, with `--prev last-month.json`.

<p align="center">
  <img src="https://raw.githubusercontent.com/Marsell-Official/marsell-aeo/main/assets/phone.png" alt="The same report on a phone" width="760">
</p>

The report is one HTML file with nothing loaded from anywhere else. It reads on a phone, follows light or dark mode, and prints.

## You beside your rivals

```bash
marsell-aeo compare yoursite.com rival-one.com rival-two.com --html compare.html
```

<p align="center">
  <img src="https://raw.githubusercontent.com/Marsell-Official/marsell-aeo/main/assets/compare.png" alt="The side-by-side page: three sites, and how many problems each has to fix" width="860">
</p>

The same crawl check is made of every site you name, and the results go on one page. The first site is yours. The page says where the others are ahead of you, with the fix for each, where you are ahead, and what no site there gets right. Under that is every check and every AI crawler, site by site:

<p align="center">
  <img src="https://raw.githubusercontent.com/Marsell-Official/marsell-aeo/main/assets/compare-checks.png" alt="Every check, made of each site the same way: a tick, a severity or a note for each site" width="860">
</p>

[Open the example](https://marsell-official.github.io/marsell-aeo/rivals/). Its three coffee roasters are made up, and the files behind it are in [`examples/rivals`](https://github.com/Marsell-Official/marsell-aeo/tree/main/examples/rivals). A site that did not answer is shown as not read, never as clean. The page carries `noindex`, since it names other people's sites: publishing it is your decision.

## Keep watching it

A site passes today and a deploy breaks it next month. Three things keep the check running by itself.

### What moved, week by week

```yaml
name: AI visibility
on:
  schedule:
    - cron: "0 6 * * 1"
  workflow_dispatch:

permissions:
  contents: write

jobs:
  track:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: Marsell-Official/marsell-aeo/track@v2
        with:
          url: https://yoursite.com
```

Each run checks the site, compares it with the run before, and commits a folder to your repository. `aeo/README.md` says what moved, newest first: what broke, what was fixed, which crawlers were shut out or let back in. Beside it are the latest report, a badge, and every run's data under its date. Nothing is deleted, so the history is yours.

To follow the answers too, put your questions in `aeo/prompts.json` (the file from step 2 above), add your OpenRouter key as a repository secret, and say yes to the paid calls:

```yaml
        with:
          url: https://yoursite.com
          ask: true
          openrouter-api-key: ${{ secrets.OPENROUTER_API_KEY }}
```

Each run then asks the engines the same questions, has a model read each answer, and writes how recommended, named and cited moved since the run before, with the answers that changed. That is one paid call for each question on each engine and one more to read each answer: 16 questions on four engines is 64 answers and 64 readings a run. The run's page says what the calls cost. `read: false` leaves the answers unread, for you or your agent to read. Outside GitHub, `marsell-aeo track https://yoursite.com` does the same in any folder.

### A comment when a pull request shuts AI out

```yaml
name: AI crawl check
on: pull_request

permissions:
  contents: read
  pull-requests: write

jobs:
  aeo:
    runs-on: ubuntu-latest
    steps:
      # ... your own steps that deploy this pull request's preview ...
      - uses: Marsell-Official/marsell-aeo@v2
        with:
          url: ${{ steps.deploy.outputs.url }}  # the preview of this pull request
          base-url: https://yoursite.com        # the live site
          comment: true
          ignore: indexable                     # most preview hosts mark every page noindex
```

The check is made of the preview and of the live site in the same run, and the comment says only what the change did: the crawlers it shuts out, the problems it adds, each with the fix. There is one comment a pull request. It is rewritten on every push, it says so when the problem is gone, and nothing is posted while there is nothing to report. Without `base-url`, the comment lists the problems found and says it cannot tell which are new.

### A badge

<p>
  <img src="https://raw.githubusercontent.com/Marsell-Official/marsell-aeo/main/assets/badge.svg" alt="AI engines: can read this site" height="20">
  <img src="https://raw.githubusercontent.com/Marsell-Official/marsell-aeo/main/assets/badge-shut-out.svg" alt="AI engines: shut out of part of this site" height="20">
</p>

```bash
marsell-aeo badge https://yoursite.com -o badge.svg
```

It writes one small SVG that says what the check found, and prints the line to paste into a README or a site's footer. The weekly run above keeps one up to date at `aeo/badge.svg`. `--endpoint badge.json` writes the same thing for a shields.io endpoint badge.

## Ways to run it

### In your coding agent

```bash
# Claude Code
/plugin marketplace add Marsell-Official/marsell-aeo
/plugin install marsell-aeo@marsell

# Codex, Cursor and other agents that read skills
npx skills add Marsell-Official/marsell-aeo
```

Then say *"Run an AEO audit of yoursite.com."* The [skill](https://github.com/Marsell-Official/marsell-aeo/blob/main/skills/marsell-aeo/SKILL.md) takes the agent through both halves: it runs the check, confirms the facts with you, writes the questions, collects and reads the answers, and hands you the report with the work in order.

### In your terminal

| Command | What it does |
|---|---|
| `marsell-aeo check <site>` | Can AI crawlers reach and read this site. `--html`, `--json`, `--md` write the report; `--archetype` adds the facts check; `--page /path` reads one more page; `--ignore <check>` leaves a check out of the count; `--verbose` shows the why and the source of every check. |
| `marsell-aeo compare <site> <rival>...` | Your site beside the rivals you name, on one page. Takes addresses or checks saved with `--json`. |
| `marsell-aeo track <site>` | This week's run, kept in a folder with what moved since the last one. `--ask` also asks the engines and has a model read the answers. |
| `marsell-aeo diff before.json after.json` | What changed between two saved checks. `--fail-on` fails when the change added a problem at that severity. |
| `marsell-aeo badge <site>` | A badge that says whether AI engines can read the site. |
| `marsell-aeo ask prompts.json` | Ask the engines through your OpenRouter key. `--dry-run` shows the plan; `--engines` and `--model` choose who is asked. |
| `marsell-aeo label answers.json` | Have a model read each answer through your OpenRouter key. `--dry-run` shows the plan; `--reader` picks the model. |
| `marsell-aeo read answers.json` | Print the answers so each can be read. `--unlabelled` for the ones left; `--template` for an empty labels file. |
| `marsell-aeo score answers.json` | Count and list what to do. `--labels`, `--prev`, and the same output flags as `check`. |
| `marsell-aeo report` | One HTML page with the site check, the answers, or both. |
| `marsell-aeo llms <site>` | Write a starting `llms.txt` from the sitemap. |
| `marsell-aeo bots` | The 24 crawlers this tool knows, each with its maker's page. `--robots` prints the `robots.txt` lines that let the answer crawlers in. |

### In CI

A deploy can block every AI crawler with one line of `robots.txt` and nobody notices for a month. This fails the build instead:

```yaml
name: AI crawl check
on:
  push:
    branches: [main]
  schedule:
    - cron: "0 6 * * 1"

jobs:
  aeo:
    runs-on: ubuntu-latest
    steps:
      - id: aeo
        uses: Marsell-Official/marsell-aeo@v2
        with:
          url: https://yoursite.com
          fail-on: high
      - uses: actions/upload-artifact@v7
        if: always()
        with:
          name: ai-crawl-report
          path: ${{ steps.aeo.outputs.report-html }}
```

The findings are written to the job summary, and the HTML report is there to upload. `fail-on` takes `critical`, `high`, `medium`, `low` or `none`. If your firewall challenges requests from GitHub's runners, the check will say the site did not answer; allow the runner or set `probe: false`. The weekly run and the pull-request comment are [above](#keep-watching-it).

### On a server, for other people's sites

A check opens the address it is given, and the addresses that site names: a redirect, a sitemap, a subdomain. On your own computer that is yours to decide. On a server that checks whatever a visitor types, an address could name the server itself or a machine on its private network. `--public-only` closes that:

```
marsell-aeo check "$SITE" --public-only --json report.json
```

- Only addresses on the public internet are opened, on ports 80 and 443. Each hop of a redirect is checked the same way.
- The connection goes to the very address that was checked, so a name cannot answer one address for the check and another for the connection.
- No saved check is read from a file, and no proxy from the environment is used.
- A site that is refused exits with status 3 and says why. Nothing is sent to it.

`MARSELL_AEO_PUBLIC_ONLY=1` in the environment does the same. Run each check as its own process with a time limit: a very large site can take minutes.

## Why you can trust what it says

- **Sources, not folklore.** Each check names the documentation it rests on: OpenAI's, Anthropic's, Perplexity's and Google's pages on their own crawlers, Google's guide to AI features in Search, and RFC 9309. `marsell-aeo bots` prints all 24 crawlers with their links.
- **`robots.txt` read by the standard.** The most specific group wins, the longest matching rule wins, `Allow` wins a tie, an empty `Disallow` allows everything, and a `robots.txt` that answers with a server error is treated as a full block, because that is how a crawler treats it.
- **It says what it cannot know.** A request that carries a crawler's name from your laptop is not the crawler. When a firewall turns one away, the report says so and tells you to confirm in the firewall's own bot log before changing anything.
- **Counting and reading are kept apart.** The code counts links and labels. It does not decide what a sentence means. When a model does the reading, every label names the model, and the report says how many answers a model read.
- **Nothing leaves your machine** except requests to the sites you check and, when you run `ask` or `label`, to OpenRouter with your key.

## Questions

**Do I need `llms.txt`?** Google says its AI features do not use it. So the check reports whether one is there and never fails a site for lacking it. If you want one, `marsell-aeo llms` drafts it from your sitemap.

**Is an answer from the API the same as the answer in the app?** Not always. The app adds its own search, memory and location. `ask` records the model and the surface with every answer so you know what you measured, and you can paste app answers into the same file.

**How many questions, how often?** Twelve to twenty, the same ones each time. Answers vary from run to run, so compare runs a week or more apart and read a single change as a hint, not a trend.

**Can it check a competitor's site?** Yes. `check` works on any public site, and `compare` puts yours beside theirs.

**What does it cost?** The crawl check, the side-by-side page, the badge and the weekly crawl run make no paid calls. `ask` and `label` spend your own OpenRouter credit: one paid call for each question on each engine, and one for each answer a model reads. Both count the calls for you before anything is sent.

## Try it on a broken site

The repo carries a small coffee shop that gets nearly everything wrong, so you can see a failing report without breaking your own site:

```bash
python skills/marsell-aeo/scripts/tests/demo_site.py
python skills/marsell-aeo/scripts/aeo.py check http://127.0.0.1:8765 --archetype dtc --html report.html
```

Its report is [live here](https://marsell-official.github.io/marsell-aeo/demo/), and the files behind it are in [`examples/demo-site`](https://github.com/Marsell-Official/marsell-aeo/tree/main/examples/demo-site).

## When you want the work done too

This tool finds the problems. [Marsell](https://getmarsell.com) is an AI for marketing, sales and content creation. It asks ChatGPT, Claude, Gemini, Perplexity and Google AI Overviews your buyers' questions each week, drafts the pages and the outreach the answers point to, and shows what moved.

It also speaks MCP, so the agent that ran this audit can carry on inside it:

```bash
claude mcp add --transport http marsell https://getmarsell.com/mcp
```

See [`AGENTS.md`](https://github.com/Marsell-Official/marsell-aeo/blob/main/AGENTS.md) for how an agent works with it.

## Develop

```bash
python -m unittest discover -s skills/marsell-aeo/scripts/tests
python site/build.py _site
```

The first line runs the tests, with no network. The second builds the [project's website](https://marsell-official.github.io/marsell-aeo/) into a folder: the front page in `site/`, and the three example pages made by the tool from `examples/`.

Standard library only, Python 3.9 or newer, and it stays that way. Changes are listed in [`CHANGELOG.md`](https://github.com/Marsell-Official/marsell-aeo/blob/main/CHANGELOG.md). Issues and pull requests are welcome, most of all a crawler we do not know yet, with a link to its maker's page.

## License

MIT. See [`LICENSE`](https://github.com/Marsell-Official/marsell-aeo/blob/main/LICENSE).
