# AI crawl check: https://northsidecoffee.example/

**AI engines are shut out of part of this site. 2 critical problems, 10 to fix in all.**

2 critical · 2 high · 3 medium · 3 low · 5 passed

## To fix

### CRITICAL: robots.txt blocks 2 AI search crawlers

OAI-SearchBot (ChatGPT search) on /, /about, /blog and /pricing: `Disallow: /` in its own group; PerplexityBot (Perplexity) on /, /about, /blog and /pricing: `Disallow: /` in its own group.

**Why it matters.** These crawlers build the index an assistant searches before it answers. A page they may not fetch cannot be cited or recommended by that assistant. OpenAI: a site opted out of OAI-SearchBot is not shown in ChatGPT search answers. A robots.txt change takes about a day to apply. Perplexity: PerplexityBot surfaces and links sites in its search results. It is not used for model training.

**The fix.** Remove the Disallow that catches them, or add a group for each crawler above your wildcard group. A crawler with its own group ignores the * group.

```
User-agent: OAI-SearchBot
Allow: /

User-agent: PerplexityBot
Allow: /
```

Source: https://developers.openai.com/api/docs/bots

### CRITICAL: 1 page tells search engines not to index it

noindex on /about, in a robots meta tag or an X-Robots-Tag header.

**Why it matters.** Google: to be shown in AI Overviews or AI Mode, a page must be indexed. A noindex page is in no index, so no assistant that searches can find it.

**The fix.** Remove noindex from the pages buyers should find. It is often left on from a staging setup.

Source: https://developers.google.com/search/docs/fundamentals/ai-optimization-guide

### HIGH: robots.txt blocks 1 AI live-answer crawler

Google-Extended (Gemini grounding and training) on /, /about, /blog and /pricing: `Disallow: /` in its own group.

**Why it matters.** These fetch a page at the moment a person asks about it, or ground an answer in it. Google: a control token with no request of its own. Blocking it keeps the site out of Gemini's grounding and training. Google Search is unaffected.

**The fix.** Remove the Disallow that catches them, or add a group for each crawler above your wildcard group. A crawler with its own group ignores the * group.

```
User-agent: Google-Extended
Allow: /
```

Source: https://developers.google.com/crawling/docs/crawlers-fetchers/google-common-crawlers

### HIGH: 1 page is empty until JavaScript runs

/pricing has 4 words in its HTML.

**Why it matters.** Google says it can process JavaScript. OpenAI, Anthropic and Perplexity do not say their crawlers run it, so words that exist only after scripts run may never reach them.

**The fix.** Send the words in the HTML itself: server-side rendering, static generation, or pre-rendering for the pages buyers read.

Source: https://developers.google.com/search/docs/crawling-indexing/javascript/javascript-seo-basics

### MEDIUM: Requests in the name of 2 AI crawlers were turned away

A browser got the homepage. The same request naming Claude-SearchBot (answered 403, a challenge page) and Claude-User (answered 403, a challenge page) did not. These requests came from the computer that ran this check, not from the crawler's own network, so confirm in the firewall's bot log before changing anything.

**Why it matters.** robots.txt can say yes while the firewall says no, and the crawler only meets the firewall. A firewall that checks crawler IP addresses may turn away a request that only carries the crawler's name and still let the real crawler in.

**The fix.** In your CDN or firewall, allow each AI crawler by its user agent together with its maker's published IP ranges. On Cloudflare, check the AI bot settings under Security, and note that Bot Fight Mode cannot be skipped by a custom rule.

Source: https://docs.perplexity.ai/docs/resources/perplexity-crawlers

### MEDIUM: The pricing page shows no price until scripts run

/pricing answered 200 with 4 words and no price among them.

**Why it matters.** An assistant asked what you cost answers from what it can read. With no price in the HTML it guesses from other sites or from habit, which is how invented prices and invented free trials get said.

**The fix.** Write the prices, the billing period and whether there is a free plan or trial as plain text in the page's HTML.

### MEDIUM: No Product block found

Looked on the homepage and the product pages found. Check one product page directly with --page /products/your-product.

**Why it matters.** Shopping answers quote price and stock. Read from Product and Offer data they are exact; read from page text they are a guess, and a wrong price or a sold-out recommendation costs the sale.

**The fix.** Put Product and Offer JSON-LD in each product page's HTML with price, priceCurrency and availability. Most store platforms do this by default; a custom theme may have removed it.

### LOW: The homepage is missing a meta description

Read from the homepage's HTML.

**Why it matters.** The title and description are the first words a search index stores for a page and the label an assistant shows beside a link.

**The fix.** Add a title that names the business and what it is, and a one-sentence description.

### LOW: Structured data does not name the business

None of the JSON-LD blocks is an Organization, LocalBusiness, Person or SoftwareApplication with a name.

**Why it matters.** This is the block that tells a machine which business the site belongs to, in the business's own words.

**The fix.** Add this to the homepage, with the name exactly as you write it everywhere else.

```
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "Organization",
  "name": "Northside Coffee Roasters",
  "url": "https://northsidecoffee.example/"
}
</script>
```

### LOW: Most sitemap dates are the same day

24 of 24 dated pages say 2026-11-26.

**Why it matters.** Google uses lastmod only when it is consistently and verifiably accurate. One date stamped on every page at build time teaches a crawler to ignore the field, so a real update goes unnoticed.

**The fix.** If those pages did not all change that day, write each page's own last change instead of the build date.

Source: https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap

## Crawler by crawler

| Crawler | Used for | / | /pricing | /about | /blog | Live request |
|---|---|---|---|---|---|---|
| OAI-SearchBot | Search index: ChatGPT search | **blocked** | **blocked** | **blocked** | **blocked** | got the page |
| PerplexityBot | Search index: Perplexity | **blocked** | **blocked** | **blocked** | **blocked** | got the page |
| Claude-SearchBot | Search index: Claude search | allowed | allowed | allowed | allowed | **challenged (403)** |
| Googlebot | Search index: Google Search, AI Overviews and AI Mode | allowed | allowed | allowed | allowed | not sent |
| Bingbot | Search index: Bing and Copilot | allowed | allowed | allowed | allowed | not sent |
| Applebot | Search index: Siri, Spotlight and Safari | allowed | allowed | allowed | allowed | not sent |
| MistralAI-Index | Search index: Mistral's search index | allowed | allowed | allowed | allowed | not sent |
| Amzn-SearchBot | Search index: Alexa and Amazon search | allowed | allowed | allowed | allowed | not sent |
| ChatGPT-User | Live answers: ChatGPT opening a page for a user | allowed | allowed | allowed | allowed | got the page |
| Perplexity-User | Live answers: Perplexity opening a page for a user | allowed | allowed | allowed | allowed | got the page |
| Claude-User | Live answers: Claude opening a page for a user | allowed | allowed | allowed | allowed | **challenged (403)** |
| Google-Extended | Live answers: Gemini grounding and training | **blocked** | **blocked** | **blocked** | **blocked** | not sent |
| MistralAI-User | Live answers: Mistral's assistant opening a page for a user | allowed | allowed | allowed | allowed | not sent |
| DuckAssistBot | Live answers: DuckDuckGo's AI-assisted answers | allowed | allowed | allowed | allowed | not sent |
| Amzn-User | Live answers: Alexa fetching a page for a user | allowed | allowed | allowed | allowed | not sent |
| Meta-ExternalFetcher | Live answers: Meta AI opening a page for a user | allowed | allowed | allowed | allowed | not sent |
| GPTBot | Training: OpenAI model training | **blocked** | **blocked** | **blocked** | **blocked** | got the page |
| ClaudeBot | Training: Anthropic model training | **blocked** | **blocked** | **blocked** | **blocked** | **challenged (403)** |
| Applebot-Extended | Training: Apple model training | allowed | allowed | allowed | allowed | not sent |
| MistralAI-Training | Training: Mistral model training | allowed | allowed | allowed | allowed | not sent |
| Meta-ExternalAgent | Training: Meta model training | allowed | allowed | allowed | allowed | not sent |
| Amazonbot | Training: Amazon's products and model training | allowed | allowed | allowed | allowed | not sent |
| CCBot | Training: Common Crawl, the open archive many models train on | **blocked** | **blocked** | **blocked** | **blocked** | not sent |
| Bytespider | Training: ByteDance model training | allowed | allowed | allowed | allowed | not sent |

## Can AI engines get in?

- ✅ **The site answers**. https://northsidecoffee.example/ answered 200 in 0.56 s.
- ✅ **robots.txt is readable**. https://northsidecoffee.example/robots.txt holds 2 groups of rules and names 1 sitemap.
- ❌ **robots.txt blocks 2 AI search crawlers** (critical). OAI-SearchBot (ChatGPT search) on /, /about, /blog and /pricing: `Disallow: /` in its own group; PerplexityBot (Perplexity) on /, /about, /blog and /pricing: `Disallow: /` in its own group.
- ❌ **robots.txt blocks 1 AI live-answer crawler** (high). Google-Extended (Gemini grounding and training) on /, /about, /blog and /pricing: `Disallow: /` in its own group.
- ℹ️ **3 training crawlers blocked, by your choice**. robots.txt blocks GPTBot, ClaudeBot and CCBot.
- ❌ **Requests in the name of 2 AI crawlers were turned away** (medium). A browser got the homepage. The same request naming Claude-SearchBot (answered 403, a challenge page) and Claude-User (answered 403, a challenge page) did not. These requests came from the computer that ran this check, not from the crawler's own network, so confirm in the firewall's bot log before changing anything.

## Can they read the pages?

- ❌ **1 page tells search engines not to index it** (critical). noindex on /about, in a robots meta tag or an X-Robots-Tag header.
- ✅ **Pages may be quoted**. No nosnippet or max-snippet:0 on the pages checked.
- ❌ **1 page is empty until JavaScript runs** (high). /pricing has 4 words in its HTML.
- ❌ **The pricing page shows no price until scripts run** (medium). /pricing answered 200 with 4 words and no price among them.

## Do the pages say who you are?

- ❌ **The homepage is missing a meta description** (low). Read from the homepage's HTML.
- ✅ **Structured data is present and valid**. JSON-LD types found: Blog.
- ❌ **Structured data does not name the business** (low). None of the JSON-LD blocks is an Organization, LocalBusiness, Person or SoftwareApplication with a name.
- ❌ **No Product block found** (medium). Looked on the homepage and the product pages found. Check one product page directly with --page /products/your-product.
- ℹ️ **No questions answered on the pages checked**. 0 headings written as a question, and no FAQPage block.

## Can they find every page, and tell what is new?

- ✅ **The sitemap lists the site's pages**. 24 pages in 1 sitemap file.
- ❌ **Most sitemap dates are the same day** (low). 24 of 24 dated pages say 2026-11-26.
- ℹ️ **No llms.txt**. https://northsidecoffee.example/llms.txt answered 404.

## Pages read

| Page | Status | Words in HTML | Structured data |
|---|---:|---:|---|
| / | 200 | 368 | none |
| /pricing | 200 | 4 | none |
| /about | 200 | 366 | none |
| /blog | 200 | 367 | Blog |

Made with [marsell-aeo](https://github.com/Marsell-Official/marsell-aeo) 2.2.1.
