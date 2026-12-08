#!/usr/bin/env python3
"""Unit tests for marsell-aeo scripts (site_check.py and score_answers.py)."""

from __future__ import annotations

import unittest
import site_check
import score_answers


class TestSiteCheck(unittest.TestCase):
    def test_rfc9309_empty_disallow_means_allow_all(self) -> None:
        robots = """
        User-agent: *
        Disallow:

        User-agent: OAI-SearchBot
        Disallow:
        """
        groups, _ = site_check.parse_robots(robots)
        allowed, _ = site_check.evaluate_robots(groups, "OAI-SearchBot", "/pricing")
        self.assertTrue(allowed)
        allowed_star, _ = site_check.evaluate_robots(groups, "PerplexityBot", "/blog")
        self.assertTrue(allowed_star)

    def test_rfc9309_longest_match_and_wildcards(self) -> None:
        robots = """
        User-agent: OAI-SearchBot
        Disallow: /docs
        Allow: /docs/public$
        Allow: /docs/guides/*
        """
        groups, _ = site_check.parse_robots(robots)
        self.assertFalse(site_check.evaluate_robots(groups, "OAI-SearchBot", "/docs")[0])
        self.assertFalse(site_check.evaluate_robots(groups, "OAI-SearchBot", "/docs/public/secret")[0])
        self.assertTrue(site_check.evaluate_robots(groups, "OAI-SearchBot", "/docs/public")[0])
        self.assertTrue(site_check.evaluate_robots(groups, "OAI-SearchBot", "/docs/guides/aeo")[0])

    def test_specific_group_overrides_wildcard(self) -> None:
        robots = """
        User-agent: *
        Disallow: /

        User-agent: OAI-SearchBot
        Allow: /
        """
        groups, _ = site_check.parse_robots(robots)
        self.assertTrue(site_check.evaluate_robots(groups, "OAI-SearchBot", "/pricing")[0])
        allowed_other, via_other = site_check.evaluate_robots(groups, "PerplexityBot", "/pricing")
        self.assertFalse(allowed_other)
        self.assertEqual(via_other, "wildcard")

    def test_sitemap_uniform_lastmod_detection(self) -> None:
        urls = "".join(
            f"<url><loc>https://example.com/p{i}</loc><lastmod>2026-11-26</lastmod></url>"
            for i in range(25)
        )
        xml = f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
        dates, children = site_check.parse_sitemap_lastmod(xml)
        self.assertEqual(len(dates), 25)
        self.assertEqual(children, [])
        summary = site_check.analyze_lastmod_uniformity(dates)
        self.assertTrue(summary["uniform"])
        self.assertEqual(summary["topDate"], "2026-11-26")

        varied_dates = [f"2026-11-{i:02d}" for i in range(1, 26)]
        self.assertFalse(site_check.analyze_lastmod_uniformity(varied_dates)["uniform"])

    def test_inspect_html_detects_js_shell_noindex_and_pricing(self) -> None:
        shell_html = '<html><head><meta name="robots" content="noindex,follow"></head><body><div id="root"></div><script>boot()</script></body></html>'
        info = site_check.inspect_html(shell_html, path="/pricing")
        self.assertTrue(info["jsOnlyShell"])
        self.assertTrue(info["noindex"])
        self.assertFalse(info["rawPricingVisible"])

        rich_pricing = (
            '<html><head><link rel="canonical" href="https://example.com/pricing"></head>'
            "<body><h1>Pricing</h1><p>Solo plan is $49 a month. " + ("clear details " * 80) + "</p></body></html>"
        )
        info_rich = site_check.inspect_html(rich_pricing, path="/pricing")
        self.assertFalse(info_rich["jsOnlyShell"])
        self.assertFalse(info_rich["noindex"])
        self.assertTrue(info_rich["rawPricingVisible"])
        self.assertEqual(info_rich["canonical"], "https://example.com/pricing")


class TestScoreAnswers(unittest.TestCase):
    def test_host_matching_rejects_suffix_collision(self) -> None:
        self.assertTrue(score_answers.host_matches("https://docs.getmarsell.com/mcp", "getmarsell.com"))
        self.assertTrue(score_answers.host_matches("https://www.getmarsell.com/pricing", "getmarsell.com"))
        self.assertFalse(score_answers.host_matches("https://notgetmarsell.com/pricing", "getmarsell.com"))

    def test_decoupled_scoring_aio_denominator_mixup_and_diff(self) -> None:
        baseline = [
            # Cited in background, NOT named in prose and NOT recommended -> citedNotRecommended
            {
                "promptId": "p1",
                "promptText": "best ai marketing tool",
                "cohort": "category",
                "engine": "openai",
                "text": "Buffer and Jasper are popular options.",
                "citations": ["https://getmarsell.com/compare", "https://hubspot.com/best-tools"],
                "proseNamed": False,
                "recommended": False,
                "rivals": ["Buffer", "Jasper"],
            },
            # Empty Google AIO check -> excluded from buyerAnswers denominator, counted in aioChecked
            {
                "promptId": "p1",
                "promptText": "best ai marketing tool",
                "cohort": "category",
                "engine": "google_aio",
                "status": "noanswer",
                "text": "",
                "citations": [],
            },
            # Vendorless opening
            {
                "promptId": "p2",
                "promptText": "done for you marketing for small business",
                "cohort": "job",
                "engine": "anthropic",
                "text": "Done-for-you marketing means outsourcing campaigns to a team.",
                "citations": [],
                "proseNamed": False,
                "recommended": False,
                "rivals": [],
            },
            # Same-name brand mix-up -> excluded from wins
            {
                "promptId": "p3",
                "promptText": "best minimalist leather shoes",
                "cohort": "category",
                "engine": "perplexity",
                "text": "Marsell is an Italian footwear label.",
                "citations": ["https://getmarsell.com/"],
                "proseNamed": True,
                "recommended": True,
                "otherBrandMixup": "Marsèll Footwear",
            },
            # Direct brand prompt with hallucination -> excluded from buyer denominator, captured in factErrors
            {
                "promptId": "b1",
                "promptText": "Is getmarsell.com legit?",
                "cohort": "brand",
                "engine": "anthropic",
                "text": "Start with a free trial to evaluate it.",
                "citations": ["https://getmarsell.com/"],
                "proseNamed": True,
                "recommended": False,
                "wrongClaims": [{"said": "Start with a free trial", "fact": "No free plan and no trial."}],
            },
        ]

        res = score_answers.score_answers(baseline, target_domain="getmarsell.com")
        c = res["counts"]
        self.assertEqual(c["buyerAnswers"], 3)  # p1 openai, p2 anthropic, p3 mixup (AIO empty + brand excluded)
        self.assertEqual(c["cited"], 1)         # p1 cited; p3 mixup excluded
        self.assertEqual(c["named"], 0)         # p1 was silent background citation -> NOT named!
        self.assertEqual(c["recommended"], 0)
        self.assertEqual(c["citedNotRecommended"], 1)
        self.assertEqual(c["vendorlessQuestions"], 1)
        self.assertEqual(c["aioChecked"], 1)
        self.assertEqual(c["aioShown"], 0)
        self.assertEqual(len(res["mixups"]), 1)
        self.assertEqual(len(res["factErrors"]), 1)
        self.assertEqual(res["topCitedDomains"][0]["domain"], "hubspot.com")

        # Next week: p1 flips to recommended
        next_week = [
            {
                **baseline[0],
                "text": "Marsell runs marketing end to end.",
                "proseNamed": True,
                "recommended": True,
            },
            baseline[2],
        ]
        res2 = score_answers.score_answers(next_week, target_domain="getmarsell.com", prev_answers=baseline)
        self.assertEqual(res2["diff"]["sharedBuyerQuestions"], 2)
        self.assertEqual(res2["diff"]["recommendedDelta"], 1)
        self.assertEqual(res2["diff"]["namedDelta"], 1)


if __name__ == "__main__":
    unittest.main()
