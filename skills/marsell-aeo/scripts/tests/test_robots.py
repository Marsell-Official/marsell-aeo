"""robots.txt, read the way RFC 9309 says a crawler reads it."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from marsell_aeo import bots, robots  # noqa: E402


def allowed(text: str, bot: str, path: str = "/", fallback=None) -> bool:
    return robots.evaluate(robots.parse(text), bot, path, fallback=fallback).allowed


class Robots(unittest.TestCase):
    def test_empty_disallow_allows_everything(self) -> None:
        text = "User-agent: *\nDisallow:\n\nUser-agent: OAI-SearchBot\nDisallow:\n"
        self.assertTrue(allowed(text, "OAI-SearchBot", "/pricing"))
        self.assertTrue(allowed(text, "PerplexityBot", "/blog"))

    def test_longest_match_wins_and_wildcards_work(self) -> None:
        text = "User-agent: OAI-SearchBot\nDisallow: /docs\nAllow: /docs/public$\nAllow: /docs/guides/*\n"
        self.assertFalse(allowed(text, "OAI-SearchBot", "/docs"))
        self.assertFalse(allowed(text, "OAI-SearchBot", "/docs/public/secret"))
        self.assertTrue(allowed(text, "OAI-SearchBot", "/docs/public"))
        self.assertTrue(allowed(text, "OAI-SearchBot", "/docs/guides/aeo"))

    def test_allow_wins_a_tie(self) -> None:
        self.assertTrue(allowed("User-agent: *\nDisallow: /page\nAllow: /page\n", "GPTBot", "/page"))

    def test_a_crawler_with_its_own_group_ignores_the_wildcard_group(self) -> None:
        text = "User-agent: *\nDisallow: /\n\nUser-agent: OAI-SearchBot\nAllow: /\n"
        self.assertTrue(allowed(text, "OAI-SearchBot", "/pricing"))
        verdict = robots.evaluate(robots.parse(text), "PerplexityBot", "/pricing")
        self.assertFalse(verdict.allowed)
        self.assertEqual(verdict.via, "wildcard")
        self.assertEqual(verdict.rule, "Disallow: /")

    def test_its_own_group_with_no_matching_rule_is_still_its_own(self) -> None:
        verdict = robots.evaluate(robots.parse("User-agent: *\nDisallow: /\n\nUser-agent: GPTBot\nDisallow: /private\n"), "GPTBot", "/")
        self.assertTrue(verdict.allowed)
        self.assertEqual(verdict.via, "explicit")

    def test_several_user_agent_lines_share_one_group(self) -> None:
        text = "User-agent: GPTBot\nUser-agent: ClaudeBot\nDisallow: /\n"
        self.assertFalse(allowed(text, "GPTBot"))
        self.assertFalse(allowed(text, "ClaudeBot"))
        self.assertTrue(allowed(text, "OAI-SearchBot"))

    def test_names_match_whatever_their_case_and_never_by_prefix(self) -> None:
        text = "user-agent: gptbot\ndisallow: /\n"
        self.assertFalse(allowed(text, "GPTBot"))
        self.assertTrue(allowed("User-agent: Claude\nDisallow: /\n", "ClaudeBot"), "a group for Claude is not a group for ClaudeBot")

    def test_comments_and_rules_before_any_group_are_ignored(self) -> None:
        text = "Disallow: /\n# a comment\nUser-agent: * # everyone\nDisallow: /cart # the basket\n"
        self.assertTrue(allowed(text, "GPTBot", "/"))
        self.assertFalse(allowed(text, "GPTBot", "/cart"))

    def test_no_file_means_no_rules(self) -> None:
        verdict = robots.evaluate(robots.parse(""), "GPTBot", "/")
        self.assertTrue(verdict.allowed)
        self.assertEqual(verdict.via, "default")

    def test_sitemaps_are_collected(self) -> None:
        parsed = robots.parse("Sitemap: https://example.com/a.xml\nUser-agent: *\nAllow: /\nsitemap: https://example.com/b.xml\n")
        self.assertEqual(parsed.sitemaps, ["https://example.com/a.xml", "https://example.com/b.xml"])

    def test_applebot_follows_googlebot_when_it_has_no_group(self) -> None:
        # Apple: "If robots instructions don't mention Applebot but do mention Googlebot, the Apple robot will follow Googlebot instructions."
        text = "User-agent: Googlebot\nDisallow: /private\n\nUser-agent: *\nDisallow: /\n"
        applebot = next(bot for bot in bots.BOTS if bot.token == "Applebot")
        self.assertEqual(applebot.fallback, "Googlebot")
        self.assertTrue(allowed(text, "Applebot", "/", fallback=applebot.fallback))
        self.assertFalse(allowed(text, "Applebot", "/private", fallback=applebot.fallback))


class Bots(unittest.TestCase):
    def test_every_crawler_has_a_known_role_and_a_unique_name(self) -> None:
        tokens = [bot.token.lower() for bot in bots.BOTS]
        self.assertEqual(len(tokens), len(set(tokens)))
        for bot in bots.BOTS:
            self.assertIn(bot.role, bots.ROLE_ORDER)
            self.assertTrue(bot.powers)

    def test_training_crawlers_do_not_decide_answers(self) -> None:
        by_name = {bot.token: bot for bot in bots.BOTS}
        self.assertTrue(bots.reaches_answers(by_name["OAI-SearchBot"]))
        self.assertTrue(bots.reaches_answers(by_name["Claude-User"]))
        self.assertFalse(bots.reaches_answers(by_name["GPTBot"]))
        self.assertFalse(bots.reaches_answers(by_name["CCBot"]))


if __name__ == "__main__":
    unittest.main()
