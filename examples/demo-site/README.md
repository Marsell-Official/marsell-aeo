# A site that gets it wrong

Northside Coffee Roasters does not exist. It is a small site in [`tests/demo_site.py`](../../skills/marsell-aeo/scripts/tests/demo_site.py), built to fail the crawl check in the ways real sites do, so you can see a failing report without breaking your own.

What is wrong with it:

- `robots.txt` blocks OAI-SearchBot and PerplexityBot by name, so ChatGPT search and Perplexity cannot index it.
- It blocks Google-Extended, which keeps it out of Gemini's grounding.
- Its firewall answers any request that carries a Claude crawler's name with a "Just a moment..." page.
- The about page is marked `noindex`.
- The pricing page is an empty shell until JavaScript runs, so no price can be read.
- The homepage has no description, and nothing in its structured data names the business or its products.
- Every page in the sitemap carries the same date.

It also blocks GPTBot, ClaudeBot and CCBot. The report shows that as the owner's choice and does not count it as a problem.

**[Open the report](https://marsell-official.github.io/marsell-aeo/demo/)**, or read [`site.md`](site.md) here. The same report is in this folder as [`report.html`](report.html).

## Make it again

```bash
python examples/demo-site/make.py
```

It starts the site on your computer, checks it, and writes `site.json`, `site.md` and `report.html` here. The check reaches the site at a local address such as `http://127.0.0.1:52114`. Because this report is published, that address is written as `northsidecoffee.example`, a name nobody can register. Every finding is the check's own.

To run the check on it yourself, by hand:

```bash
python skills/marsell-aeo/scripts/tests/demo_site.py
python skills/marsell-aeo/scripts/aeo.py check http://127.0.0.1:8765 --archetype dtc --html report.html
```
