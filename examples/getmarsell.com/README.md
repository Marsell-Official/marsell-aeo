# Our own audit, 5 December 2026

This is the audit Marsell ran on itself, published as it came out: recommended in 0 of 48 buyer answers, named in 0, cited in 0, with 3 wrong facts said about us. The story is on [our blog](https://getmarsell.com/blog/marsell-aeo-baseline-audit-2026).

**[Open the report](https://marsell-official.github.io/marsell-aeo/getmarsell/)**. That page is made from the files in this folder each time the project's site is published. The same report is here as [`report.html`](report.html).

## What is here

| File | What it is |
|---|---|
| [`prompts.json`](prompts.json) | The 15 questions: 12 a buyer would ask, 3 about us by name. |
| [`answers.json`](answers.json) | The 60 answers from ChatGPT, Claude, Gemini and Perplexity, with their labels. |
| [`answers.md`](answers.md), [`score.json`](score.json) | What `marsell-aeo score` makes of them. |
| [`site.json`](site.json), [`site.md`](site.md) | The crawl check of getmarsell.com. |
| [`report.html`](report.html) | Both halves as one page. |

## What the data is, and is not

The questions, the engines, the labels and the cited pages are the record of Marsell's own weekly check, the one the product runs.

- **The answer text is a one-line summary of each answer, not the answer word for word.** The record this was built from holds a summary of each answer. In your own audit, keep the whole text.
- **The labels are Marsell's reading**, made by a model when the check ran: who each answer recommended, and where an answer contradicted a confirmed fact.
- **Citations are attached to an answer only where the record says exactly which answer cited the page.** One page whose record was ambiguous is left out. So the list of cited pages is a floor, not a full count.
- The crawl check is of the live site and will change as the site does. It was last run on 8 December 2026.

Two numbers differ from the blog post, and both differences are in how things are counted:

- The post counts every business an answer mentions (Buffer in 21 answers). This example counts the businesses each answer put forward as a choice (Buffer in 18), which is what the `rivals` label means.
- The post calls two questions unclaimed. By this tool's rule, a question is open only when every engine named no business at all, and that is true of one: "done for you marketing for small business". On "AI marketing agent", three engines named nobody and Gemini named a few.

## Make it again

```bash
cd examples/getmarsell.com
python ../../skills/marsell-aeo/scripts/aeo.py check https://getmarsell.com --json site.json --md site.md -q
python ../../skills/marsell-aeo/scripts/aeo.py score answers.json --json score.json --md answers.md -q
python ../../skills/marsell-aeo/scripts/aeo.py report --site site.json --answers answers.json -o report.html -q
```
