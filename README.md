<p align="center">
  <img src="assets/banner.png" alt="marsell-aeo. What does AI say when your buyers ask?" width="100%">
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
  <img src="https://img.shields.io/badge/python-3.9%2B-eafa73?labelColor=121216" alt="Python 3.9 or newer">
  <img src="https://img.shields.io/badge/dependencies-none-eafa73?labelColor=121216" alt="No dependencies">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-eafa73?labelColor=121216" alt="MIT license"></a>
</p>

<p align="center">
  <a href="https://marsell-official.github.io/marsell-aeo/getmarsell/"><b>Open a real report</b></a> ·
  <a href="https://marsell-official.github.io/marsell-aeo/demo/">Open a failing site's report</a> ·
  <a href="https://marsell-official.github.io/marsell-aeo/">Website</a>
</p>

## Try it

```bash
uvx --from git+https://github.com/Marsell-Official/marsell-aeo marsell-aeo check https://yoursite.com
```

No `uv`? It is one folder of standard-library Python:

```bash
git clone https://github.com/Marsell-Official/marsell-aeo
python marsell-aeo/skills/marsell-aeo/scripts/aeo.py check https://yoursite.com
```

There is no account, no API key and nothing to install. The check sends ordinary web requests to the site you name and to nobody else.

<p align="center">
  <img src="assets/terminal.png" alt="The crawl check in a terminal: which AI crawlers are blocked, and the lines to paste into robots.txt" width="760">
</p>

## What it tells you

An audit has two halves. The first needs nothing but the site's address. The second needs the answers themselves.

### 1. Can AI engines reach and read your site?

```bash
marsell-aeo check https://yoursite.com --html report.html
```

<p align="center">
  <img src="assets/report-crawlers.png" alt="The report's crawler table: 24 AI crawlers, what robots.txt tells each one, and what happened when the homepage was asked for under that crawler's name" width="860">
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
  <img src="assets/report-fix.png" alt="One failing check in the report: what was found, why it matters, the fix and a robots.txt snippet with a copy button" width="860">
</p>

Keeping **training** crawlers out (GPTBot, ClaudeBot, CCBot and the rest) is your choice and is shown as one. It is never counted as a problem, because blocking training does not take a site out of live answers.

### 2. What do they say when your buyers ask?

<p align="center">
  <img src="assets/report-answers.png" alt="The answer report: recommended, named and cited counted separately, then every question against every engine" width="860">
</p>

This is our own audit, run on 5 December 2026: recommended in 0 of 48 buyer answers, with 3 wrong facts said about us. We published it as it is. [Open the report](https://marsell-official.github.io/marsell-aeo/getmarsell/) to see all of it. The data behind it is in [`examples/getmarsell.com`](examples/getmarsell.com), and the story is on [our blog](https://getmarsell.com/blog/marsell-aeo-baseline-audit-2026).

The steps:

**Write the questions once.** Twelve to twenty questions a buyer would type, kept the same every time so a change in the numbers is a change in the answers. [`references/archetypes.md`](skills/marsell-aeo/references/archetypes.md) has the patterns for eight kinds of business.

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

**Read them.** Whether an answer recommends you is a matter of meaning, so the scorer never guesses it from keywords. A reader (your agent, or you) marks each answer: recommended, named, who else was named, any wrong fact. `marsell-aeo read answers.json --unlabelled` prints what is still unread, and an answer nobody has read is counted as unread, not as a loss.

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
  <img src="assets/phone.png" alt="The same report on a phone" width="760">
</p>

The report is one HTML file with nothing loaded from anywhere else. It reads on a phone, follows light or dark mode, and prints.

## Three ways to run it

### In your coding agent

```bash
# Claude Code
/plugin marketplace add Marsell-Official/marsell-aeo
/plugin install marsell-aeo@marsell

# Codex, Cursor and other agents that read skills
npx skills add Marsell-Official/marsell-aeo
```

Then say *"Run an AEO audit of yoursite.com."* The [skill](skills/marsell-aeo/SKILL.md) takes the agent through both halves: it runs the check, confirms the facts with you, writes the questions, collects and reads the answers, and hands you the report with the work in order.

### In your terminal

| Command | What it does |
|---|---|
| `marsell-aeo check <site>` | Can AI crawlers reach and read this site. `--html`, `--json`, `--md` write the report; `--archetype` adds the facts check; `--page /path` reads one more page; `--verbose` shows the why and the source of every check. |
| `marsell-aeo ask prompts.json` | Ask the engines through your OpenRouter key. `--dry-run` shows the plan; `--engines` and `--model` choose who is asked. |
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

The findings are written to the job summary, and the HTML report is there to upload. `fail-on` takes `critical`, `high`, `medium`, `low` or `none`. If your firewall challenges requests from GitHub's runners, the check will say the site did not answer; allow the runner or set `probe: false`.

## Why you can trust what it says

- **Sources, not folklore.** Each check names the documentation it rests on: OpenAI's, Anthropic's, Perplexity's and Google's pages on their own crawlers, Google's guide to AI features in Search, and RFC 9309. `marsell-aeo bots` prints all 24 crawlers with their links.
- **`robots.txt` read by the standard.** The most specific group wins, the longest matching rule wins, `Allow` wins a tie, an empty `Disallow` allows everything, and a `robots.txt` that answers with a server error is treated as a full block, because that is how a crawler treats it.
- **It says what it cannot know.** A request that carries a crawler's name from your laptop is not the crawler. When a firewall turns one away, the report says so and tells you to confirm in the firewall's own bot log before changing anything.
- **Counting and reading are kept apart.** The code counts links and labels. It does not decide what a sentence means.
- **Nothing leaves your machine** except requests to the site you check and, when you run `ask`, to OpenRouter with your key.

## Questions

**Do I need `llms.txt`?** Google says its AI features do not use it. So the check reports whether one is there and never fails a site for lacking it. If you want one, `marsell-aeo llms` drafts it from your sitemap.

**Is an answer from the API the same as the answer in the app?** Not always. The app adds its own search, memory and location. `ask` records the model and the surface with every answer so you know what you measured, and you can paste app answers into the same file.

**How many questions, how often?** Twelve to twenty, the same ones each time. Answers vary from run to run, so compare runs a week or more apart and read a single change as a hint, not a trend.

**Can it check a competitor's site?** Yes. `check` works on any public site.

**What does it cost?** The crawl check costs nothing. `ask` spends your own OpenRouter credit: one paid call for each question on each engine, counted for you before anything is sent.

## Try it on a broken site

The repo carries a small coffee shop that gets nearly everything wrong, so you can see a failing report without breaking your own site:

```bash
python skills/marsell-aeo/scripts/tests/demo_site.py
python skills/marsell-aeo/scripts/aeo.py check http://127.0.0.1:8765 --archetype dtc --html report.html
```

Its report is [live here](https://marsell-official.github.io/marsell-aeo/demo/), and the files behind it are in [`examples/demo-site`](examples/demo-site).

## When you want the work done too

This tool finds the problems. [Marsell](https://getmarsell.com) is an AI for marketing, sales and content creation. It asks ChatGPT, Claude, Gemini, Perplexity and Google AI Overviews your buyers' questions each week, drafts the pages and the outreach the answers point to, and shows what moved.

It also speaks MCP, so the agent that ran this audit can carry on inside it:

```bash
claude mcp add --transport http marsell https://getmarsell.com/mcp
```

See [`AGENTS.md`](AGENTS.md) for how an agent works with it.

## Develop

```bash
python -m unittest discover -s skills/marsell-aeo/scripts/tests
python site/build.py _site
```

The first line runs the tests, with no network. The second builds the [project's website](https://marsell-official.github.io/marsell-aeo/) into a folder: the front page in `site/`, and the two example reports made by the tool from `examples/`.

Standard library only, Python 3.9 or newer, and it stays that way. Changes are listed in [`CHANGELOG.md`](CHANGELOG.md). Issues and pull requests are welcome, most of all a crawler we do not know yet, with a link to its maker's page.

## License

MIT. See [`LICENSE`](LICENSE).
