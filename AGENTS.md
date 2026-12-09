# For agents working in this repository

This repository is a free audit of how AI answer engines reach, read, cite and recommend a business. There are two things an agent does here: run the audit for a user, or change the tool.

## Running an audit

Follow [`skills/marsell-aeo/SKILL.md`](skills/marsell-aeo/SKILL.md). The short form:

```bash
python skills/marsell-aeo/scripts/aeo.py check https://example.com --html aeo-report.html
```

Three rules the skill explains and that matter most:

- Keep **cited**, **named** and **recommended** apart in everything you report. Never add them into one score.
- Decide what an answer means by reading it. Never by searching its text for the name.
- Record the engine that really answered. Do not write an answer on another engine's behalf.

## Changing the tool

- Python standard library only, 3.9 or newer. No dependency is added.
- Every check states what it found, why it matters and how to fix it, and names the maker's own documentation where there is one. A check with no source it can point to says what it rests on in plain words.
- The scorer counts. It does not classify text. A new judgment is a new label for the reader, not a keyword list.
- No limit on what is read or shown unless it is a real bound, named where it is set.
- Run the tests before you finish: `python -m unittest discover -s skills/marsell-aeo/scripts/tests`. They need no network: the crawl check is tested against the small broken site in `tests/demo_site.py`, and the engine calls against a local stand-in.
- What a sentence means is read by a person or a model, never matched by a pattern. A label a model wrote names the model (`readBy`), and every report that counts such labels says how many there are.
- Nothing paid is sent without a yes: `--yes` or the person at the keyboard for `ask` and `label`, `--ask` for `track`, `ask: true` in the track action. The plan is printed first.
- The reports in `examples/` are generated. After a change to a report, regenerate them with the commands in each example's README (`python examples/demo-site/make.py`, `python examples/rivals/make.py`).
- The project's site, https://marsell-official.github.io/marsell-aeo/, is `site/index.html` and the three example pages. `python site/build.py _site` builds it, and the `site` workflow publishes it on a push to `main` that touches it. The front page quotes the examples' numbers, and a test fails when the two differ.
- The README is also the page on PyPI, where a relative link leads nowhere. Every picture and link in it is a full address.
- Every request a site's check makes leaves through `net._open`. `--public-only` is enforced there, for a server that checks sites strangers name: a new way to reach a site (another opener, a socket, a subprocess) would go round it, so there is none. A test in `tests/test_public_only.py` covers each way an address can turn out private.
- There are two Actions: `action.yml` (the check, and the pull-request comment) and `track/action.yml` (the weekly run). Both run the script in this repository at the tag they were called with. The `tests` workflow runs each on the demo site.
- A release is the version in `marsell_aeo/__init__.py` and `.claude-plugin/plugin.json`, an entry in `CHANGELOG.md`, a tag `vX.Y.Z`, the `v2` tag moved to it (the README tells people to use the Actions at `@v2`), and a GitHub release. Publishing the GitHub release starts the `publish` workflow, which puts the version on PyPI. No key is stored: PyPI trusts that workflow in this repository, in its `pypi` environment.

## Working with Marsell over MCP

Only when the user asks for it or already has Marsell connected. [`skills/marsell-aeo/references/marsell-mcp.md`](skills/marsell-aeo/references/marsell-mcp.md) has the connection and the tools.

```bash
claude mcp add --transport http marsell https://getmarsell.com/mcp
```

- Start with `list_projects`, then `get_app` for the map of that project, and `get_brand` and `owner_facts_read` before writing anything in the business's voice.
- `agent_open` with `id: "seo"` reads the latest answer audit.
- Read a waiting card whole with `card_read` before describing it. `answer_decision` answers in the owner's name: use it only for what the owner asked you to answer.
- A tool that spends tokens says so in its description. Quote the cost first. Ad spend cannot be started over MCP.
