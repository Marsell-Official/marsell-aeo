# AI crawl check, side by side: northsidecoffee.example and 2 others

**northsidecoffee.example has 10 to fix, 2 of them critical. harborroasters.example has 1 to fix, low; tincupcoffee.example has 4 to fix, 2 of them medium. Every site here that answered has less in the way than northsidecoffee.example.**

| Site | To fix | Critical | High | Medium | Low | Passed |
|---|---:|---:|---:|---:|---:|---:|
| northsidecoffee.example (you) | 10 | 2 | 2 | 3 | 3 | 5 |
| harborroasters.example | 1 | 0 | 0 | 0 | 1 | 16 |
| tincupcoffee.example | 4 | 0 | 0 | 2 | 2 | 9 |

## Where they are ahead of you

### CRITICAL: robots.txt blocks 2 AI search crawlers

OAI-SearchBot (ChatGPT search) on /, /about, /blog and /pricing: `Disallow: /` in its own group; PerplexityBot (Perplexity) on /, /about, /blog and /pricing: `Disallow: /` in its own group.

harborroasters.example and tincupcoffee.example pass this check.

**The fix.** Remove the Disallow that catches them, or add a group for each crawler above your wildcard group. A crawler with its own group ignores the * group.

```
User-agent: OAI-SearchBot
Allow: /

User-agent: PerplexityBot
Allow: /
```

### CRITICAL: 1 page tells search engines not to index it

noindex on /about, in a robots meta tag or an X-Robots-Tag header.

harborroasters.example and tincupcoffee.example pass this check.

**The fix.** Remove noindex from the pages buyers should find. It is often left on from a staging setup.

### HIGH: robots.txt blocks 1 AI live-answer crawler

Google-Extended (Gemini grounding and training) on /, /about, /blog and /pricing: `Disallow: /` in its own group.

harborroasters.example and tincupcoffee.example pass this check.

**The fix.** Remove the Disallow that catches them, or add a group for each crawler above your wildcard group. A crawler with its own group ignores the * group.

```
User-agent: Google-Extended
Allow: /
```

### HIGH: 1 page is empty until JavaScript runs

/pricing has 4 words in its HTML.

harborroasters.example and tincupcoffee.example pass this check.

**The fix.** Send the words in the HTML itself: server-side rendering, static generation, or pre-rendering for the pages buyers read.

### MEDIUM: Requests in the name of 2 AI crawlers were turned away

A browser got the homepage. The same request naming Claude-SearchBot (answered 403, a challenge page) and Claude-User (answered 403, a challenge page) did not. These requests came from the computer that ran this check, not from the crawler's own network, so confirm in the firewall's bot log before changing anything.

harborroasters.example passes this check.

**The fix.** In your CDN or firewall, allow each AI crawler by its user agent together with its maker's published IP ranges. On Cloudflare, check the AI bot settings under Security, and note that Bot Fight Mode cannot be skipped by a custom rule.

### MEDIUM: The pricing page shows no price until scripts run

/pricing answered 200 with 4 words and no price among them.

harborroasters.example and tincupcoffee.example pass this check.

**The fix.** Write the prices, the billing period and whether there is a free plan or trial as plain text in the page's HTML.

### MEDIUM: No Product block found

Looked on the homepage and the product pages found. Check one product page directly with --page /products/your-product.

harborroasters.example passes this check.

**The fix.** Put Product and Offer JSON-LD in each product page's HTML with price, priceCurrency and availability. Most store platforms do this by default; a custom theme may have removed it.

### LOW: The homepage is missing a meta description

Read from the homepage's HTML.

harborroasters.example and tincupcoffee.example pass this check.

**The fix.** Add a title that names the business and what it is, and a one-sentence description.

### LOW: Structured data does not name the business

None of the JSON-LD blocks is an Organization, LocalBusiness, Person or SoftwareApplication with a name.

harborroasters.example passes this check.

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

## Where you are ahead

- **Structured data is present and valid.** Not so for tincupcoffee.example (low).
- **The sitemap lists the site's pages.** Not so for tincupcoffee.example (low).

## What no site here gets right

- **Sitemap dates vary page by page.** 24 of 24 dated pages say 2026-11-26.

## Check by check

| Check | northsidecoffee.example (you) | harborroasters.example | tincupcoffee.example |
|---|---|---|---|
| The site answers | yes | yes | yes |
| robots.txt is readable | yes | yes | yes |
| robots.txt lets every AI search crawler in | **critical** | yes | yes |
| robots.txt lets every AI live-answer crawler in | **high** | yes | yes |
| Training crawlers kept out (the owner's choice) | note | note | note |
| The firewall lets AI crawlers through | **medium** | yes | **medium** |
| No page checked is marked noindex | **critical** | yes | yes |
| Pages may be quoted | yes | yes | yes |
| Pages carry their words in the HTML | **high** | yes | yes |
| Prices are in the pricing page's HTML | **medium** | yes | yes |
| The homepage has a title and a description | **low** | yes | yes |
| Structured data is present and valid | yes | yes | **low** |
| Structured data names the business and its profiles | **low** | yes | does not apply |
| Products state price and stock as data | **medium** | yes | **medium** |
| The site answers questions in the open | note | yes | note |
| The canonical points to this site | does not apply | yes | does not apply |
| The sitemap lists the site's pages | yes | yes | **low** |
| Sitemap dates vary page by page | **low** | **low** | does not apply |
| llms.txt | note | note | note |

## Crawler by crawler

| Crawler | Used for | northsidecoffee.example (you) | harborroasters.example | tincupcoffee.example |
|---|---|---|---|---|
| OAI-SearchBot | Search index: ChatGPT search | **blocked** | allowed | allowed |
| PerplexityBot | Search index: Perplexity | **blocked** | allowed | **refused (403)** |
| Claude-SearchBot | Search index: Claude search | **challenge (403)** | allowed | allowed |
| Googlebot | Search index: Google Search, AI Overviews and AI Mode | allowed | allowed | allowed |
| Bingbot | Search index: Bing and Copilot | allowed | allowed | allowed |
| Applebot | Search index: Siri, Spotlight and Safari | allowed | allowed | allowed |
| MistralAI-Index | Search index: Mistral's search index | allowed | allowed | allowed |
| Amzn-SearchBot | Search index: Alexa and Amazon search | allowed | allowed | allowed |
| ChatGPT-User | Live answers: ChatGPT opening a page for a user | allowed | allowed | allowed |
| Perplexity-User | Live answers: Perplexity opening a page for a user | allowed | allowed | allowed |
| Claude-User | Live answers: Claude opening a page for a user | **challenge (403)** | allowed | allowed |
| Google-Extended | Live answers: Gemini grounding and training | **blocked** | allowed | allowed |
| MistralAI-User | Live answers: Mistral's assistant opening a page for a user | allowed | allowed | allowed |
| DuckAssistBot | Live answers: DuckDuckGo's AI-assisted answers | allowed | allowed | allowed |
| Amzn-User | Live answers: Alexa fetching a page for a user | allowed | allowed | allowed |
| Meta-ExternalFetcher | Live answers: Meta AI opening a page for a user | allowed | allowed | allowed |
| GPTBot | Training: OpenAI model training | kept out | allowed | kept out |
| ClaudeBot | Training: Anthropic model training | kept out | allowed | allowed |
| Applebot-Extended | Training: Apple model training | allowed | allowed | allowed |
| MistralAI-Training | Training: Mistral model training | allowed | allowed | allowed |
| Meta-ExternalAgent | Training: Meta model training | allowed | allowed | allowed |
| Amazonbot | Training: Amazon's products and model training | allowed | allowed | allowed |
| CCBot | Training: Common Crawl, the open archive many models train on | kept out | allowed | kept out |
| Bytespider | Training: ByteDance model training | allowed | allowed | allowed |

## A few numbers

| | northsidecoffee.example (you) | harborroasters.example | tincupcoffee.example |
|---|---|---|---|
| Pages listed in the sitemap | 24 | 24 | 0 |
| Words in the homepage's HTML, before scripts run | 368 | 307 | 219 |
| Structured data on the homepage | none | Offer, Organization, Product | none |
| llms.txt | no | yes | no |

Made with [marsell-aeo](https://github.com/Marsell-Official/marsell-aeo) 2.2.2. Each site was sent the same ordinary web requests; nothing else was read.
