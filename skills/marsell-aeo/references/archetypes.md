# Eight kinds of business

Different kinds of business earn AI recommendations from different sources. A software playbook does nothing for a dentist, and a dentist's does nothing for a shop. Pick the kind first, then take the questions, the places assistants read, and the fixes from its section.

The kind is also what `aeo check --archetype <kind>` takes. For `local` and `law` it checks that the address, telephone and opening hours are stated as data. For `dtc` it checks product price and stock. For `creator` and `individual` it checks that the person is named with links to their profiles. For the others it adds nothing to the crawl check and still shapes the questions.

In the question patterns below, "Category" is the `category` cohort, "Job / problem" is `job`, "Rival" is `rival`, "Local" is `place` and "Brand" is `brand`.

## 1. `saas` (SaaS, developer tools, AI apps, APIs)

- **Typical buyer prompts:**
  - Category: "best `<category>` for `<ICP>`", "open source `<category>` alternatives"
  - Job / problem: "how to `<solve workflow pain>` without `<manual bottleneck>`"
  - Rival: "`<incumbent>` vs `<rival>`", "cheaper alternative to `<incumbent>`"
- **Primary citation surfaces:** Independent software roundups, GitHub READMEs and docs subdomains (`docs.*`), Reddit (`r/SaaS`, `r/selfhosted`, domain subreddits), YouTube walkthroughs, G2 / Capterra / Hacker News threads.
- **High-leverage fixes:**
  - Keep `/pricing` in raw HTML with explicit tiers and free-trial / no-trial wording.
  - Check `docs.*` subdomain `robots.txt` separately from the marketing domain.
  - Audit embedded npm / PyPI package install snippets for outdated pinned major versions.
  - Publish direct comparison pages using verified competitor facts (never cite rival marketing slogans as neutral proof).

## 2. `dtc` (Shopify, ecommerce, consumer goods)

- **Typical buyer prompts:**
  - Category: "best `<product type>` for `<use case / fit / budget>`"
  - Job / problem: "does `<product>` run small?", "how to clean / care for `<material>`"
  - Rival: "`<brand A>` vs `<brand B>` `<product>`"
- **Primary citation surfaces:** Product feeds (ChatGPT shopping feeds, Google Merchant Center), Reddit buying advice threads, YouTube unboxings/reviews, Wirecutter / editorial gift guides, Trustpilot / Judge.me reviews.
- **High-leverage fixes:**
  - Serve structured `Product` + `Offer` JSON-LD with real price, currency, and live stock status (`InStock` / `OutOfStock`) in initial HTML.
  - Publish sizing, care, and material fit guides that answer concrete buyer objections.
  - Keep shipping regions, return windows, and warranty terms stated plainly in raw HTML to stop free-shipping or region hallucinations.

## 3. `local` (Clinics, trades, gyms, restaurants, local services)

- **Typical buyer prompts:**
  - Local: "best `<service>` in `<city/neighborhood>`", "emergency `<trade>` near `<area>`"
  - Job / problem: "how much does `<service>` cost in `<city>`?", "same day `<service>` `<city>`"
  - Brand: "`<business name>` `<city>` reviews", "is `<business name>` open on Sunday?"
- **Primary citation surfaces:** Google Business Profile, Yelp, Apple Maps, TripAdvisor, Nextdoor, local city Reddit threads, local news directories.
- **High-leverage fixes:**
  - Keep Name, Address, Phone (NAP), service area, hours, and starting prices identical across site HTML (`LocalBusiness` schema), GBP, and directories.
  - Publish dedicated service + city pages with concrete price ranges and response times.
  - Collect steady, authentic customer reviews on the directories AI assistants actually retrieve for that city.

## 4. `law` (Law firms, medical practices, accounting, regulated advisors)

- **Typical buyer prompts:**
  - Local + practice area: "best `<practice area>` lawyer in `<city/state>`"
  - Job / problem: "what to do after `<regulated event>` in `<jurisdiction>`", "typical fee structure for `<matter>`"
  - Brand: "`<firm name>` reviews", "`<attorney/advisor name>` credentials"
- **Primary citation surfaces:** State bar / medical board directories, Avvo, Justia, Martindale-Hubbell, Super Lawyers, official credentials pages, local news quotes.
- **High-leverage fixes:**
  - Publish plain-language jurisdiction-specific guides with clear author credentials, bar/license numbers, and "last reviewed" dates.
  - Never fabricate testimonials, guaranteed outcomes, or undisclosed endorsements (strictly follow bar advertising rules and FTC disclosure rules).
  - Verify assistants do not misstate jurisdictions served, consultation fees, or practice areas.

## 5. `creator` (YouTube channels, newsletters, podcasts, courses)

- **Typical buyer prompts:**
  - Category: "best YouTube channels / newsletters about `<niche>`", "best `<topic>` podcast for `<level>`"
  - Job / problem: "where to learn `<skill>` from scratch"
  - Brand: "who runs `<channel/newsletter>`?", "is `<course>` worth it?"
- **Primary citation surfaces:** YouTube transcripts and chapters, Substack / newsletter archives, Reddit recommendations, podcast directories, curated "best of" lists.
- **High-leverage fixes:**
  - Publish clean episode/video text summaries and transcripts on a crawlable site linked via `sameAs`.
  - Keep sponsor/pricing/archive pages in raw HTML so assistants stop quoting outdated subscriber counts or dead offers.
  - Earn inclusion in niche recommendation threads and newsletter directories.

## 6. `individual` (Consultants, fractional executives, coaches, authors)

- **Typical buyer prompts:**
  - Category: "best fractional `<role>` for `<stage>`", "top `<topic>` keynote speaker"
  - Job / problem: "how to hire a `<specialist>` for `<project>`"
  - Brand: "who is `<name>`?", "`<name>` books / talks / consulting"
- **Primary citation surfaces:** LinkedIn, personal canonical domain with `Person` schema + `sameAs`, podcast guest appearances, published essays, conference speaker bios.
- **High-leverage fixes:**
  - Resolve same-name ambiguity aggressively: state full name, specialty, past work, and canonical profiles in the first paragraph of the homepage and `/about`.
  - Update outdated job titles across old bios and podcast show notes that models still retrieve.

## 7. `creative` (Design studios, video agencies, branding & marketing agencies)

- **Typical buyer prompts:**
  - Category: "best `<specialty>` agency for `<industry/stage>`"
  - Job / problem: "how much does a `<deliverable>` cost?", "agency vs freelancer for `<deliverable>`"
  - Brand: "`<agency>` portfolio / pricing / clients"
- **Primary citation surfaces:** Clutch, DesignRush, Behance / Dribbble, Awwwards, case study pages with measurable client outcomes, founder interviews.
- **High-leverage fixes:**
  - Avoid image-only or JS-only portfolio shells: write crawlable text case studies naming the problem, deliverable, timeline, and real metrics.
  - State typical project minimums, turnaround times, and service scope in plain HTML so assistants match you to qualified buyers.

## 8. `enterprise` (Multi-stakeholder B2B platforms, security & infrastructure vendors)

- **Typical buyer prompts:**
  - Category: "enterprise `<category>` platforms with `<compliance: SOC 2 / HIPAA / SSO>`"
  - Job / problem: "how to evaluate `<category>` for `<scale/deployment requirement>`"
  - Rival: "`<vendor A>` vs `<vendor B>` for `<enterprise requirement>`"
- **Primary citation surfaces:** Analyst summaries (Gartner Peer Insights, Forrester mentions), Trust Center / security docs, technical architecture docs, peer engineering blogs, G2 Enterprise grids.
- **High-leverage fixes:**
  - Keep security certifications (`SOC 2 Type II`, `ISO 27001`, `HIPAA`, `GDPR`, data residency, SSO/SAML) and deployment models in crawlable HTML (not locked behind PDFs or gated forms).
  - Publish transparent implementation timelines, integration lists, and total-cost factors to win `citedNotRecommended` comparisons.
