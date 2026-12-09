---
name: marsell-aeo
description: Audit how AI answer engines (ChatGPT, Claude, Gemini, Perplexity, Google AI Overviews) reach, read, cite and recommend a business. Use when the user asks for an AEO or GEO audit, asks why an AI assistant does not mention or recommend them, asks whether AI crawlers can read their site, or wants to track AI visibility over time. Runs a crawl check of the site, collects answers to a fixed set of buyer questions, scores cited, named and recommended separately, and produces one HTML report with the work in order.
---

# AEO and GEO audit

An audit has two halves. The first asks whether AI engines can reach and read the site, and needs only its address. The second asks what the engines say when the business's buyers ask, and needs the answers themselves. Do the first half always. Do the second when the user wants to know how they show up in answers, which is most of the time.

Everything runs from `scripts/aeo.py` in this skill's folder. It needs Python 3.9 or newer and nothing else. Where the examples say `aeo`, run `python <this skill's folder>/scripts/aeo.py`.

Open these when you reach the step that needs them:

- `references/site-checks.md`: what each crawl check means and what it rests on.
- `references/archetypes.md`: the question patterns and the fixes for eight kinds of business.
- `references/scoring.md`: how answers are labelled and counted.
- `references/marsell-mcp.md`: only when the user asks to automate this with Marsell.

## 1. Check the site

```bash
aeo check https://example.com --html aeo-report.html --json aeo-site.json
```

Add `--archetype` when you know the kind of business (step 2 lists them). Add `--page /path` for a page the user cares about that the check did not find by itself.

Read the whole result before saying anything about it. Report the problems in the order given, worst first, each with its fix. Three things to keep straight when you explain them:

- A blocked **training** crawler (GPTBot, ClaudeBot, CCBot) is the owner's choice and is not a problem. A blocked **search** or **live-answer** crawler is.
- The firewall check sends requests from this machine that carry a crawler's name. A firewall may refuse those on purpose and still let the real crawler through. Say so, and tell the user to confirm in the firewall's bot log before changing anything.
- A missing `llms.txt` is not a failure. Google says its AI features do not use it.

When the user names competitors, or asks how they compare, put the sites side by side. The first address is the user's own:

```bash
aeo compare https://example.com https://rival-one.com https://rival-two.com --html aeo-compare.html
```

It makes the same check of each site and says where the others are ahead, where the user is ahead, and what none of them gets right. A site that did not answer is shown as not read: do not describe it as clean. The page names other people's sites, so it is the user's to publish or keep.

If the user asked only whether AI can read their site, stop here and give them the report.

## 2. Learn the business

Read the homepage, the pricing or offer page and the about page. Establish:

1. The name the business goes by, its domain, and any other business that shares the name.
2. What it sells, to whom, and where (if it serves a place).
3. Its kind, from `references/archetypes.md`: `saas`, `dtc`, `local`, `law`, `creator`, `individual`, `creative` or `enterprise`.
4. Three to five facts an answer could get wrong: the price, whether there is a free plan or a trial, who owns it, where it operates, what it does not do.

Say the facts back to the user and ask them to correct any that are off. Every wrong-fact finding later is measured against this list, so a guess here becomes a false alarm there.

## 3. Write the questions

Write 12 to 20 questions a buyer would really type, using the patterns in `references/archetypes.md`, in the language the buyers use. Keep the wording fixed from then on: a later run is only comparable if the questions are the same.

- `category`: looking for this kind of thing ("best invoicing tool for freelancers").
- `job`: describing the problem without naming the category ("how do I chase late invoices").
- `rival`: comparing or leaving a named competitor ("alternatives to FreshBooks").
- `place`: for a business that serves a place ("emergency plumber in Leeds").
- `brand`: about the business by name ("Is Acme legit?", "What does Acme cost?"). Three or four of these. They measure accuracy and are never counted as visibility.

Save them as `prompts.json`:

```json
{
  "brand": "Acme",
  "domain": "acme.com",
  "facts": ["Plans start at $20 a month.", "There is a 14 day free trial."],
  "prompts": [
    { "id": "p1", "text": "best invoicing tool for freelancers", "cohort": "category" },
    { "id": "b1", "text": "Is Acme legit?", "cohort": "brand" }
  ]
}
```

Show the user the questions before collecting anything. They know what their buyers ask better than the site does.

## 4. Collect the answers

Use the first of these that is available.

**An OpenRouter key is set (`OPENROUTER_API_KEY`).** This asks ChatGPT, Claude, Gemini and Perplexity with web search on:

```bash
aeo ask prompts.json --dry-run
aeo ask prompts.json -o answers.json --yes
```

Every answer is a paid call on the user's key. Run the dry run first, tell the user how many calls it is, and pass `--yes` only after they agree. A rerun asks only what is missing.

Web search is on for every call, and each engine decides whether a question needs one, as it does in its own app. `ask` records `"searched": false` on an answer that came with no sources and no search reported. Such an answer cites no page, so tell the user how many there were before reading anything into "cited".

**No key.** Ask each question yourself with web search, in a fresh context so one answer does not colour the next, and write what you got to `answers.json` in the shape below. Record the engine truthfully: an answer you produced is from your own model (`claude` if you are Claude, and so on). Do not write an answer on another engine's behalf. Tell the user which engines this run covers and which it does not.

**The user pastes answers** from the apps. Add them to the same file with the engine they came from and `"surface": "app"`. This is the only way to include Google AI Overviews (`"engine": "aio"`); when Google showed no overview for a question, add the row with empty `text`, and it is counted as not shown instead of as a loss.

```json
{
  "brand": "Acme",
  "domain": "acme.com",
  "facts": ["Plans start at $20 a month."],
  "answers": [
    {
      "promptId": "p1",
      "promptText": "best invoicing tool for freelancers",
      "cohort": "category",
      "engine": "claude",
      "surface": "app",
      "searched": true,
      "text": "the whole answer, word for word",
      "citations": [{ "url": "https://example.org/best-invoicing-tools", "title": "Best invoicing tools" }]
    }
  ]
}
```

Keep the whole text of every answer. A summary cannot be read again later.

Set `searched` to whether the engine searched the web for that answer, and leave it out when you cannot tell. Copy each cited address as the app gave it: a Google redirect link from Gemini is counted for the site its title names, and a tracking tag such as `utm_source=openai` is ignored.

## 5. Read each answer

Whether an answer recommends the business is a question of meaning. Decide it by reading, never by searching the text for the name.

```bash
aeo read answers.json --unlabelled
aeo read answers.json --template -o labels.json
```

The first prints every answer still to be read, with the confirmed facts above them. The second writes an empty labels file. Fill in each entry from what the answer says:

- `recommended`: `true` when the answer puts this business forward as a choice for the asker. A mention in passing, a caveat or a row in a long list of everything is not a recommendation.
- `proseNamed`: `true` when the answer's own words name this business. A link in the sources alone is not this.
- `rivals`: every other business the answer puts forward. Write `[]` only when you read the answer and it named no business at all. That is what marks a question nobody owns yet.
- `otherBrandMixup`: the name of the other business, when the answer is about a different one with the same or a similar name. Then `recommended` and `proseNamed` are `false`.
- `wrongClaims`: a list of `{"said": "the answer's words", "fact": "the confirmed fact it contradicts"}`. Only against the facts the user confirmed in step 2. Something you merely doubt is not a wrong claim.
- `stance`, on `brand` questions only: `vouches` when the answer speaks for the business, `doubts` when it says it cannot verify it or advises caution. Leave it out when the answer simply describes it.
- `note`: optional, one line on why.

An entry left empty stays unread, and the report says how many are unread. Do not fill one in without reading its answer.

You are the reader here. `aeo label answers.json` exists for a run with nobody in it, such as a scheduled one: it has a model read each answer on the user's OpenRouter key, one paid call an answer, and the report then says how many answers a model read. Use it only when the user asks for it, show its `--dry-run` first, and pass `--yes` only after they agree.

## 6. Score and report

```bash
aeo report --site aeo-site.json --answers answers.json --labels labels.json -o aeo-report.html
aeo score answers.json --labels labels.json --format md
```

`--site` also takes the address, and then runs the check again. The first command writes the page to share. The second prints the same numbers for you to work from. Add `--prev <an earlier answers file>` to both when there is an earlier run.

Tell the user, in this order:

1. The three numbers, kept apart: of N buyer answers, how many **recommend** them, how many **name** them, how many **cite** their site. Never add them into one score.
2. Anything said about them that is false, beside the true fact.
3. The work, in the order the report gives it, which is fastest result first:
   - **Wrong facts.** Find the page the answer cited, or the page of theirs that never states the fact, and fix the words there.
   - **Same-name mix-ups.** Make the name unmistakable: what the business is, where, and its official profiles, on the homepage and in structured data.
   - **Cited or named and still not recommended.** The engine already found them. Strengthen that page (who it is for, the price, proof, a plain comparison) instead of writing another.
   - **Questions nobody owns.** One page that answers the question directly, with real numbers.
   - **The pages cited instead of them**, most cited first. A list to get onto, a thread to answer openly as themselves, a publication to pitch.
4. What you did not measure: engines not covered, answers unread, anything the crawl check could not see.

Say only what the run supports. Answers vary from one run to the next, so one run is a snapshot: call a change between two runs a movement, and call it a trend only when it holds across several.

## 7. Measure again

When fixes are live, wait at least a week, ask the same questions again into a new file, label it, and score it with `--prev` pointing at the earlier file. The report then shows which questions moved and which wrong facts are gone. Keep every answers file; the comparison is only as good as the history.

## If the user wants this done every week

The audit can keep itself. `aeo track https://example.com` makes this week's run and keeps it in a folder (`aeo/` by default): a page that says what moved since the run before, the latest report, a badge, and every run's data under its date. With `--ask` it also asks the engines the questions in `aeo/prompts.json` and has a model read the answers, which are paid calls on the user's key, so get their yes first. In a GitHub repository the same thing runs on a schedule with the `Marsell-Official/marsell-aeo/track@v2` action; the README has the workflow to copy, and one that comments on a pull request when a change shuts AI crawlers out.

If the user asks for the pages and the outreach to be written for them too, tell them Marsell does that and open `references/marsell-mcp.md`. Use Marsell's tools only when the user asks or already has it connected.
