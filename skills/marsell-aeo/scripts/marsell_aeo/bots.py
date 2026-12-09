"""The crawlers AI answer engines send, by what each one is for.

Three roles, because blocking each means something different:

- search:   builds the index an assistant searches. Blocked means the site cannot appear in that assistant's answers.
- live:     fetches a page at the moment a person asks, or grounds an answer in it.
- training: collects text for model training. Blocking it is the owner's choice and hides nothing from live answers.

Every token and role is from its maker's own page (`docs`), read on 8 December 2026. The user-agent strings
are the makers' published examples, except Anthropic's: Anthropic publishes its three tokens and no strings, so
the probe sends a string that names the token, which is what a firewall rule matches on. A `ua` of None means
no probe is sent for that crawler: it is a control token with no request of its own, or its maker verifies it
by IP address, so a copy of its name from elsewhere says nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

OPENAI_DOCS = "https://developers.openai.com/api/docs/bots"
ANTHROPIC_DOCS = "https://support.claude.com/en/articles/8896518"
PERPLEXITY_DOCS = "https://docs.perplexity.ai/docs/resources/perplexity-crawlers"
GOOGLE_DOCS = "https://developers.google.com/crawling/docs/crawlers-fetchers/google-common-crawlers"
APPLE_DOCS = "https://support.apple.com/en-us/119829"
MISTRAL_DOCS = "https://docs.mistral.ai/robots"
AMAZON_DOCS = "https://developer.amazon.com/docs/amazonbot/amazonbot"
META_DOCS = "https://developers.facebook.com/documentation/sharing/webmasters/web-crawlers"


@dataclass(frozen=True)
class Bot:
    token: str
    maker: str
    role: str  # "search" | "live" | "training"
    powers: str  # what a person knows it as
    ua: Optional[str] = None  # sent by the live-request probe; None: no probe
    docs: str = ""
    note: str = ""  # what the maker says about it, in short
    fallback: Optional[str] = None  # the group it follows when robots.txt has none of its own


BOTS: Tuple[Bot, ...] = (
    # --- search: the index an assistant searches ---
    Bot(
        "OAI-SearchBot", "OpenAI", "search", "ChatGPT search",
        ua="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36; compatible; OAI-SearchBot/1.4; +https://openai.com/searchbot",
        docs=OPENAI_DOCS,
        note="OpenAI: a site opted out of OAI-SearchBot is not shown in ChatGPT search answers. A robots.txt change takes about a day to apply.",
    ),
    Bot(
        "PerplexityBot", "Perplexity", "search", "Perplexity",
        ua="Mozilla/5.0 (compatible; PerplexityBot/1.0; +https://perplexity.ai/perplexitybot)",
        docs=PERPLEXITY_DOCS,
        note="Perplexity: PerplexityBot surfaces and links sites in its search results. It is not used for model training.",
    ),
    Bot(
        "Claude-SearchBot", "Anthropic", "search", "Claude search",
        ua="Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Claude-SearchBot/1.0; +https://www.anthropic.com)",
        docs=ANTHROPIC_DOCS,
        note="Anthropic: blocking Claude-SearchBot stops Claude from indexing the site for search and may reduce its visibility in answers.",
    ),
    Bot(
        "Googlebot", "Google", "search", "Google Search, AI Overviews and AI Mode",
        docs=GOOGLE_DOCS,
        note="Google: AI Overviews and AI Mode show pages from the Search index, so they read what Googlebot may crawl.",
    ),
    Bot("Bingbot", "Microsoft", "search", "Bing and Copilot", docs="https://www.bing.com/webmasters/help/which-crawlers-does-bing-use-8c184ec0"),
    Bot(
        "Applebot", "Apple", "search", "Siri, Spotlight and Safari",
        docs=APPLE_DOCS,
        note="Apple: with no Applebot group in robots.txt, Applebot follows the Googlebot group.",
        fallback="Googlebot",
    ),
    Bot("MistralAI-Index", "Mistral", "search", "Mistral's search index", docs=MISTRAL_DOCS),
    Bot("Amzn-SearchBot", "Amazon", "search", "Alexa and Amazon search", docs=AMAZON_DOCS),
    # --- live: fetched when a person asks, or used to ground an answer ---
    Bot(
        "ChatGPT-User", "OpenAI", "live", "ChatGPT opening a page for a user",
        ua="Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ChatGPT-User/1.0; +https://openai.com/bot",
        docs=OPENAI_DOCS,
        note="OpenAI: ChatGPT-User acts for a person who asked, so robots.txt rules may not apply to it.",
    ),
    Bot(
        "Perplexity-User", "Perplexity", "live", "Perplexity opening a page for a user",
        ua="Mozilla/5.0 (compatible; Perplexity-User/1.0; +https://perplexity.ai/perplexity-user)",
        docs=PERPLEXITY_DOCS,
        note="Perplexity: a person asked for the fetch, so Perplexity-User generally ignores robots.txt.",
    ),
    Bot(
        "Claude-User", "Anthropic", "live", "Claude opening a page for a user",
        ua="Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Claude-User/1.0; +https://www.anthropic.com)",
        docs=ANTHROPIC_DOCS,
        note="Anthropic: blocking Claude-User stops Claude from retrieving the site's pages when a person asks about them.",
    ),
    Bot(
        "Google-Extended", "Google", "live", "Gemini grounding and training",
        docs=GOOGLE_DOCS,
        note="Google: a control token with no request of its own. Blocking it keeps the site out of Gemini's grounding and training. Google Search is unaffected.",
    ),
    Bot("MistralAI-User", "Mistral", "live", "Mistral's assistant opening a page for a user", docs=MISTRAL_DOCS),
    Bot("DuckAssistBot", "DuckDuckGo", "live", "DuckDuckGo's AI-assisted answers", docs="https://duckduckgo.com/duckduckgo-help-pages/results/duckassistbot"),
    Bot("Amzn-User", "Amazon", "live", "Alexa fetching a page for a user", docs=AMAZON_DOCS),
    Bot(
        "Meta-ExternalFetcher", "Meta", "live", "Meta AI opening a page for a user",
        docs=META_DOCS,
        note="Meta: the fetch was requested by a user, so this crawler may bypass robots.txt.",
    ),
    # --- training: the owner's choice ---
    Bot(
        "GPTBot", "OpenAI", "training", "OpenAI model training",
        ua="Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; GPTBot/1.4; +https://openai.com/gptbot",
        docs=OPENAI_DOCS,
    ),
    Bot(
        "ClaudeBot", "Anthropic", "training", "Anthropic model training",
        ua="Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; ClaudeBot/1.0; +claudebot@anthropic.com)",
        docs=ANTHROPIC_DOCS,
    ),
    Bot("Applebot-Extended", "Apple", "training", "Apple model training", docs=APPLE_DOCS),
    Bot("MistralAI-Training", "Mistral", "training", "Mistral model training", docs=MISTRAL_DOCS),
    Bot("Meta-ExternalAgent", "Meta", "training", "Meta model training", docs=META_DOCS),
    Bot("Amazonbot", "Amazon", "training", "Amazon's products and model training", docs=AMAZON_DOCS),
    Bot("CCBot", "Common Crawl", "training", "Common Crawl, the open archive many models train on", docs="https://commoncrawl.org/ccbot"),
    Bot("Bytespider", "ByteDance", "training", "ByteDance model training"),
)

ROLE_LABEL = {"search": "Search index", "live": "Live answers", "training": "Training"}
ROLE_ORDER = ("search", "live", "training")
# Said in place of the crawler table when robots.txt was not read (refused, in error, or the site did not answer):
# a table of "allowed" drawn from no rules would say every crawler is let in, which nobody checked.
ROBOTS_NOT_READ = "robots.txt was not read, so what it says to each crawler is not known."


def by_role(role: str) -> Tuple[Bot, ...]:
    return tuple(bot for bot in BOTS if bot.role == role)


def reaches_answers(bot: Bot) -> bool:
    """A block on these keeps a site out of answers; a block on a training bot does not."""
    return bot.role in ("search", "live")


PROBE_BOTS: Tuple[Bot, ...] = tuple(bot for bot in BOTS if bot.ua)
