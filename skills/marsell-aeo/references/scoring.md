# Scoring: how answers are labelled and counted

The scorer counts. It does not decide what an answer means. Whether an answer recommends a business, names it or states something false is a reading, made by whoever labels the answers. The one thing counted from the text itself is a citation, because a link to a domain is a fact about characters.

## The three things, kept apart

- **Cited.** The business's domain, or a subdomain of it, is among the answer's sources or links. Counted by the scorer from the citations. A lookalike domain (`notacme.com` for `acme.com`) does not count.
- **Named.** The answer's own words name the business. Label: `proseNamed`.
- **Recommended.** The answer puts the business forward as a choice for the person asking. Label: `recommended`.

They are never added into one score. A site can be a source for an answer that recommends somebody else, and that case is the most useful thing the audit finds.

## Labels

One entry for each answer, keyed by the answer's id (`<promptId>:<engine>`, printed by `aeo read`). Write them in the answers file itself, or in a separate file passed with `--labels`:

```json
{
  "labels": {
    "p1:chatgpt": {
      "recommended": false,
      "proseNamed": true,
      "rivals": ["FreshBooks", "Wave"],
      "otherBrandMixup": null,
      "wrongClaims": [{ "said": "Acme has a free plan.", "fact": "There is no free plan." }],
      "note": "Listed fourth, as the option for agencies."
    }
  }
}
```

| Label | Value | Set it when |
|---|---|---|
| `recommended` | `true` or `false` | The answer offers this business as a choice. Not for a passing mention, a caveat, or one row of an exhaustive list. |
| `proseNamed` | `true` or `false` | The answer's text names this business. A link alone is not a name. |
| `rivals` | list of names | Every other business the answer puts forward. `[]` means you read it and it named nobody. |
| `otherBrandMixup` | a name | The answer is about a different business with the same or a similar name. |
| `wrongClaims` | list of `{said, fact}` | The answer contradicts a fact the owner confirmed. |
| `stance` | `vouches` or `doubts` | On questions about the business by name: the answer speaks for it, or says it cannot verify it or urges caution. |
| `note` | one line | Why, when it is not obvious. |

A label left out or left `null` is a judgment nobody made. The answer stays **unread**, the report says how many are unread, and nothing is assumed about them. An unread answer is never counted as "left out".

## What is counted, and against what

**Buyer questions and questions about the business are separate.** Recommended, named and cited are counted over the answers to buyer questions (`category`, `job`, `rival`, `place`). Questions about the business by name (`brand`) measure accuracy: an answer to "What is Acme?" that names Acme has discovered nothing.

**Only real answers are in the total.** A call that failed is an error. A check where the engine showed nothing, which is common for Google AI Overviews, is "no answer". Neither is counted as a loss. AI Overviews get their own line: shown in so many of so many checks.

**By kind of question and by engine**, so strength on one narrow problem cannot hide absence from the category.

**Who gets named instead.** Every business in `rivals`, by how many buyer answers named it, with the business itself on the same list.

**Same-name mix-ups.** An answer with `otherBrandMixup` is not a win, whatever else it says. It is listed with the question, the engine and the other business's name.

**Wrong facts.** Every `wrongClaims` entry, on any question, with what was said beside the confirmed fact.

**Questions nobody owns.** A buyer question where every answer that was read named no business at all: `rivals` is `[]`, and the business itself was neither named nor recommended. It needs the explicit empty list. A question whose answers were not read is never reported as open.

**Pages cited instead of you.** Every source cited in a buyer answer that did not recommend the business, most cited first, with which engines cited it and what kind of page it is where the address says so (a thread, a video, a review site).

## The work, in order

The report lists five queues. The order is by how directly the work changes an answer:

1. **Correct what assistants get wrong.** A false statement is repeated to everyone who asks. Fix the page it came from.
2. **Stop being mistaken for another business.** While an engine confuses the two, nothing else lands.
3. **Strengthen the pages assistants already read.** Cited or named, not recommended: the engine found the page and chose somebody else.
4. **Answer the questions nobody owns.** No incumbent to displace.
5. **Get onto the pages cited instead.** The slowest, and the one that depends on other people.

## Comparing two runs

`--prev <earlier answers file>` compares the questions both runs share, by id. It reports the change in cited, named and recommended, which question and engine pairs moved, and which wrong facts are gone or new.

Answers differ from run to run even when nothing has changed. A single cell changing is a hint. The same change holding over several runs is a result. Keep the questions fixed, keep every answers file, and record the model and the surface with each answer (`aeo ask` does this) so that a change of model is not mistaken for a change in standing.
