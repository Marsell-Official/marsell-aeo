# The crawl check: what each result means

`aeo check <site>` answers four questions, in this order. A failing check carries a severity, what was found, why it matters, the fix, and its source. Run it with `--verbose` to see the why and the source for every check, or read them in the HTML report.

Severity is about answers, not about tidiness:

- **critical**: an engine that searches cannot use the site, or part of it, at all.
- **high**: a whole kind of crawler, or a whole page, is shut out.
- **medium**: something an answer is likely to get wrong or miss because of it.
- **low**: worth fixing when you are in the file anyway.

A check that passes says so. A check marked as a note is information and is never counted as a problem.

## The crawlers, by what they are for

Run `aeo bots` for the full list of 24 with each maker's page. They do three different jobs, and the difference decides the severity:

| Role | Examples | Blocked means |
|---|---|---|
| **Search index** | OAI-SearchBot, PerplexityBot, Claude-SearchBot, Googlebot, Bingbot, Applebot | The assistant cannot find the page when it searches before answering. Critical when the crawler is named in `robots.txt`, high when a `*` rule catches it. |
| **Live answers** | ChatGPT-User, Perplexity-User, Claude-User, Google-Extended | The assistant cannot open the page when a person asks about it, or cannot ground an answer in it. High when named, medium when a `*` rule catches it. |
| **Training** | GPTBot, ClaudeBot, CCBot, Applebot-Extended, Bytespider | The pages are kept out of future model training. This is the owner's choice. It is shown and never counted as a problem, because it does not take a site out of live answers. |

Two that are easy to get wrong:

- **Googlebot** is the crawler behind AI Overviews and AI Mode. There is no separate crawler for them, and blocking Google-Extended does not remove a site from them.
- **Google-Extended** is a token in `robots.txt`, not a crawler that makes requests. Blocking it keeps a site out of Gemini's grounding and training.

## 1. Can AI engines get in?

**The site answers.** Everything else depends on it.

**`robots.txt` is readable.** The file is read by RFC 9309:

- A crawler obeys the group that names it and ignores the `*` group when it has one of its own.
- Among matching rules the longest wins, and `Allow` wins a tie.
- `Disallow:` with nothing after it allows everything.
- `*` matches any run of characters and `$` anchors the end.
- A missing file (404) means no restrictions. A file that answers with a server error means the crawler must treat the whole site as closed until it can read it again, so that is critical.
- A site that sends its app's HTML at `/robots.txt` has no rules at all.

**Search and live-answer crawlers are allowed**, tested on the homepage and on each section the site has (pricing, about, docs, blog and so on), because a site can allow `/` and still block `/blog`.

**Subdomains.** `docs.`, `blog.` and `help.` have their own `robots.txt`, and it is often the one somebody forgot.

**The firewall.** The homepage is requested once as a browser and once under each of eight crawler names. If the browser gets the page and a crawler's name gets a 403, a 429 or a "checking your browser" page, a firewall is deciding by name.

This check cannot be certain, and says so. The requests come from the machine running the check, not from the crawler's own addresses. A firewall that verifies crawlers by IP address may refuse the name from an unknown address and still let the real crawler in. Treat the result as a reason to open the firewall's bot log, not as proof. Severity is medium for that reason.

## 2. Can they read the pages?

**No `noindex`.** Google says a page must be indexed and allowed a snippet to appear in AI Overviews or AI Mode. A `noindex` meta tag or `X-Robots-Tag` header removes the page from every index an assistant searches. It is usually left over from staging.

**Pages may be quoted.** `nosnippet`, or `max-snippet:0`, tells Google not to show any of the page's words, which rules it out of AI answers too.

**The words are in the HTML.** The page is read without running scripts. If the HTML is an empty app shell, a crawler that does not run JavaScript sees nothing. Google says it processes JavaScript; OpenAI, Anthropic and Perplexity do not say their crawlers do.

**The pricing page shows a price.** With no price in the HTML, an assistant asked what something costs answers from other sites or from habit. This is where invented prices and invented free trials come from.

## 3. Do the pages say who you are?

**Title and description**, and a **canonical** that points at this site and not at another domain.

**Structured data** that parses, and an **Organization**, **LocalBusiness** or **Person** block that names the business and links its official profiles with `sameAs`. Google's guidance is that structured data helps it understand a page and is not a requirement for AI features, so a missing block is low severity. A block that does not parse is medium, because it says nothing while looking as if it does.

**The facts for this kind of business**, only when `--archetype` is given:

- `local`, `law`: address, telephone and opening hours as data, identical to the Business Profile.
- `dtc`: Product and Offer data with price and availability.
- `creator`, `individual`: a Person with links to their profiles.

**Questions answered in the open.** Headings written as questions, or FAQ data, on the pages read. A note, never a failure.

## 4. Can they find every page, and tell what is new?

**The sitemap** exists, parses and lists pages.

**Sitemap dates vary.** Google uses `lastmod` only when it is consistently accurate. One build date stamped on every page teaches a crawler to ignore the field.

**`llms.txt`.** A missing one is a note and never a failure: Google says its AI features do not use it. One that is there but not in the usual form (a `#` title, then sections of links) is a low finding. `aeo llms <site>` drafts one from the sitemap if the owner wants one.

## What the check does not see

- It reads the homepage and one page of each kind it finds, plus any `--page` you add. It does not crawl the whole site.
- It does not run JavaScript, by design.
- It cannot see the firewall's rules, only how the firewall answered this machine.
- It cannot tell whether what a page says is true. That is the answer audit's job.

## Sources

- OpenAI's crawlers: https://developers.openai.com/api/docs/bots
- Anthropic's crawlers: https://support.claude.com/en/articles/8896518
- Perplexity's crawlers: https://docs.perplexity.ai/docs/resources/perplexity-crawlers
- Google's crawlers: https://developers.google.com/crawling/docs/crawlers-fetchers/google-common-crawlers
- Google on AI features in Search: https://developers.google.com/search/docs/fundamentals/ai-optimization-guide
- Google on `noindex` and snippets: https://developers.google.com/search/docs/crawling-indexing/robots-meta-tag
- Google on sitemaps and `lastmod`: https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap
- The robots.txt standard, RFC 9309: https://www.rfc-editor.org/rfc/rfc9309
