"""The whole site check, run against the demo site that ships beside these tests."""

import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import demo_site  # noqa: E402
from marsell_aeo import cli, llms, net, report_html, report_text, sitecheck  # noqa: E402


class DemoSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = demo_site.start()
        cls.origin = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.report = sitecheck.audit_site(cls.origin, archetype="dtc", timeout=5)
        cls.checks = {check["id"]: check for check in cls.report["checks"]}

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def failing(self, check_id: str, severity: str) -> dict:
        check = self.checks[check_id]
        self.assertEqual((check["status"], check["severity"]), ("fail", severity), check["title"])
        self.assertTrue(check["why"] and check["fix"], "a failing check says why it matters and what to do")
        return check

    def test_a_blocked_search_crawler_is_critical_and_named(self) -> None:
        check = self.failing("ai_search_access", "critical")
        self.assertIn("OAI-SearchBot", check["summary"])
        self.assertIn("PerplexityBot", check["summary"])
        self.assertNotIn("Claude-SearchBot", check["summary"])
        self.assertIn("User-agent: OAI-SearchBot\nAllow: /", check["snippet"])

    def test_a_blocked_grounding_token_is_high_and_training_is_a_choice(self) -> None:
        self.assertIn("Google-Extended", self.failing("ai_live_access", "high")["summary"])
        training = self.checks["ai_training_choice"]
        self.assertEqual(training["status"], "info")
        for name in ("GPTBot", "ClaudeBot", "CCBot"):
            self.assertIn(name, training["summary"])

    def test_the_firewall_is_caught_turning_claude_away(self) -> None:
        check = self.failing("firewall", "medium")
        self.assertIn("Claude-SearchBot", check["summary"])
        self.assertIn("challenge page", check["summary"])
        self.assertIn("from the computer that ran this check", check["summary"], "the caveat is said wherever the finding is")
        probes = {bot["token"]: bot["probe"] for bot in self.report["bots"] if bot["probe"]}
        self.assertEqual(probes["Claude-User"]["result"], "challenged")
        self.assertEqual(probes["OAI-SearchBot"]["result"], "ok")

    def test_noindex_a_script_shell_and_a_hidden_price_are_found(self) -> None:
        self.assertIn("/about", self.failing("indexable", "critical")["summary"])
        self.assertIn("/pricing", self.failing("raw_html", "high")["summary"])
        self.failing("pricing_readable", "medium")

    def test_identity_and_discovery(self) -> None:
        self.assertIn("description", self.failing("title_description", "low")["title"])
        entity = self.failing("entity", "low")
        self.assertIn('"name": "Northside Coffee Roasters"', entity["snippet"])
        self.failing("product_facts", "medium")
        self.assertIn("2026-11-26", self.failing("sitemap_dates", "low")["summary"])
        self.assertEqual(self.checks["sitemap"]["status"], "pass")
        self.assertEqual(self.checks["llms_txt"]["status"], "info", "llms.txt is a note, never a failure")

    def test_the_summary_counts_what_the_checks_say(self) -> None:
        counts = self.report["summary"]["counts"]
        for severity in sitecheck.SEVERITIES:
            self.assertEqual(counts[severity], sum(1 for c in self.report["checks"] if c["status"] == "fail" and c["severity"] == severity))
        self.assertEqual(counts["critical"], 2)
        self.assertIn("2 critical problems", self.report["summary"]["verdict"])
        self.assertTrue(sitecheck.worst_at_or_above(self.report, "critical"))

    def test_every_check_is_one_of_the_four_questions_and_cites_a_real_address(self) -> None:
        groups = {group for group, _ in sitecheck.GROUPS}
        for check in self.report["checks"]:
            self.assertIn(check["group"], groups)
            self.assertIn(check["status"], ("pass", "fail", "info", "unknown"))
            if check["source"]:
                self.assertRegex(check["source"], r"^https://")

    def test_every_renderer_shows_the_report(self) -> None:
        page = report_html.render(site=self.report)
        self.assertIn("robots.txt blocks 2 AI search crawlers", page)
        self.assertIn("Northside Coffee Roasters", page)
        # Self-contained: nothing is loaded from anywhere.
        self.assertIsNone(re.search(r"<link[^>]+href=|<script[^>]+src=|<img[^>]+src=|@import|url\(", page))
        markdown = report_text.site_markdown(self.report)
        self.assertIn("### CRITICAL: robots.txt blocks 2 AI search crawlers", markdown)
        self.assertIn("| OAI-SearchBot |", markdown)
        plain = report_text.site_terminal(self.report, paint=report_text.Paint(force=False))
        self.assertNotIn("\x1b[", plain)
        self.assertIn("BLOCKED", plain)
        json.dumps(self.report)  # the report is plain data

    def test_a_long_address_in_the_headline_is_sized_by_its_length_and_breaks_at_a_dot(self) -> None:
        page = report_html.render(site=self.report, title="northsidecoffee.example")
        self.assertIn('<h1 style="--chars:23">northsidecoffee<wbr>.example</h1>', page)
        self.assertIn("<title>AI crawl check: northsidecoffee.example</title>", page)
        words = report_html.render(site=self.report, title="Northside Coffee Roasters")
        self.assertIn('<h1 style="--chars:9">Northside Coffee Roasters</h1>', words, "a title of several words is sized by its longest word")

    def test_the_command_line_exit_code_is_for_ci(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "site.json"
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli.main(["check", self.origin, "--no-probe", "--timeout", "5", "--quiet", "--json", str(out), "--fail-on", "high"]), 1)
                self.assertEqual(cli.main([self.origin, "--no-probe", "--timeout", "5", "--quiet"]), 0, "a bare address means check, and nothing fails unless asked")
            saved = json.loads(out.read_text(encoding="utf-8"))
            self.assertNotIn("firewall", {check["id"] for check in saved["checks"]}, "--no-probe sends no request in a crawler's name")

    def test_llms_txt_is_drafted_from_the_sitemap_without_the_noindex_page(self) -> None:
        text, made_from = llms.generate(self.origin, max_pages=10, timeout=5)
        self.assertTrue(text.startswith("# Northside Coffee Roasters"))
        self.assertIn(f"[The roasting log]({self.origin}/blog): Notes from the roastery.", text)
        self.assertNotIn(f"{self.origin}/about)", text)
        self.assertEqual(made_from["pagesRead"], 10)
        self.assertEqual(made_from["pagesInSitemap"], 23)


class ProjectPage(unittest.TestCase):
    """A site that lives in a folder of its host, as a GitHub Pages project site does."""

    def test_its_sitemap_is_looked_for_in_its_own_folder(self) -> None:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args) -> None:
                del format, args

            def do_GET(self) -> None:
                base = f"http://127.0.0.1:{self.server.server_address[1]}/project/"
                pages = {
                    "/project/": ("text/html", "<!doctype html><html><head><title>Project</title></head><body><h1>Project</h1><p>A small page.</p></body></html>"),
                    "/project/sitemap.xml": ("application/xml", f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>{base}</loc></url><url><loc>{base}docs/</loc></url></urlset>'),
                }
                kind, body = pages.get(self.path, ("text/plain", ""))
                data = body.encode("utf-8")
                self.send_response(200 if self.path in pages else 404)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            report = sitecheck.audit_site(f"http://127.0.0.1:{server.server_address[1]}/project/", timeout=5, probe=False)
        finally:
            server.shutdown()
            server.server_close()
        check = {c["id"]: c for c in report["checks"]}["sitemap"]
        self.assertEqual(check["status"], "pass", check["summary"])
        self.assertIn("2 pages", check["summary"])


class AddressesTheSiteGives(unittest.TestCase):
    """robots.txt and the sitemaps are written by the site being checked, so what they name is not always a web address."""

    def test_a_sitemap_named_by_its_path_is_read_and_the_check_says_the_line_is_not_a_full_address(self) -> None:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args) -> None:
                del format, args

            def do_GET(self) -> None:
                base = f"http://127.0.0.1:{self.server.server_address[1]}"
                pages = {
                    "/": ("text/html", "<!doctype html><html><head><title>Essays</title></head><body><h1>Essays</h1><p>A small page.</p></body></html>"),
                    # The second line names a file on the computer running the check, the third is not an address at all.
                    "/robots.txt": ("text/plain", "User-agent: *\nDisallow: /cgi-bin/\n\nSitemap: /sitemap.xml\nSitemap: file:///etc/passwd\nSitemap: http://[broken\n"),
                    "/sitemap.xml": ("application/xml", f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>{base}/</loc></url><url><loc>{base}/about</loc></url></urlset>'),
                }
                kind, body = pages.get(self.path, ("text/plain", ""))
                data = body.encode("utf-8")
                self.send_response(200 if self.path in pages else 404)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        origin = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            report = sitecheck.audit_site(origin, timeout=5, probe=False)
            _, made_from = llms.generate(origin, timeout=5)
        finally:
            server.shutdown()
            server.server_close()
        check = {c["id"]: c for c in report["checks"]}["sitemap"]
        self.assertEqual(check["status"], "pass", check["summary"])
        self.assertIn("2 pages in 1 sitemap file", check["summary"])
        self.assertIn("robots.txt names it as /sitemap.xml, which is not a full address", check["summary"])
        self.assertIn(f"write it as {origin}/sitemap.xml", check["summary"])
        self.assertEqual(check["source"], sitecheck.GOOGLE_ROBOTS_TXT)
        files = {f["url"]: f for f in report["sitemaps"]["files"]}
        self.assertEqual(files["file:///etc/passwd"]["error"], "not a web address")
        self.assertEqual(report["robots"]["sitemaps"], ["/sitemap.xml", "file:///etc/passwd", "http://[broken"], "the report keeps the lines as the file has them")
        self.assertEqual(made_from["pagesInSitemap"], 1, "llms reads the same sitemap: the one page that is not the homepage")

    def test_only_web_addresses_are_ever_opened(self) -> None:
        for address in ("file:///etc/passwd", "/sitemap.xml", "ftp://example.com/sitemap.xml", "http://[broken", ""):
            got = net.fetch(address, timeout=2)
            self.assertEqual((got.status, got.error, got.body), (0, "not a web address", ""), address)

    def test_a_compressed_body_is_unpacked_up_to_a_limit_and_no_further(self) -> None:
        import gzip
        import zlib

        packed = gzip.compress(b"a" * 100_000)
        self.assertLess(len(packed), 1000, "a hundred thousand bytes travel as a few hundred")
        self.assertEqual(net._decode(packed, {"content-encoding": "gzip"}, limit=4096), ("a" * 4096, True))
        self.assertEqual(net._decode(packed, {"content-encoding": "gzip"}), ("a" * 100_000, False))
        self.assertEqual(net._decode(gzip.compress(b"one ") + gzip.compress(b"two"), {}), ("one two", False), "two members, one after another")
        self.assertEqual(net._decode(gzip.compress(b"whole") + b"\x00\x00not gzip", {}), ("whole", False), "bytes after the last member")
        self.assertEqual(net._decode(packed[: len(packed) // 2], {"content-encoding": "gzip"})[0][:10], "a" * 10, "cut short on the wire: what came is read")
        self.assertEqual(net._decode(zlib.compress(b"deflated"), {"content-encoding": "deflate"}), ("deflated", False))
        self.assertEqual(net._decode(b"plain text", {"content-encoding": "gzip"}), ("plain text", False), "labelled gzip, sent plain")

    def test_a_body_left_packed_is_unpacked_when_asked(self) -> None:
        import gzip

        got = net.Fetched(url="https://example.com/sitemap.xml", status=200, headers={"content-encoding": "gzip"}, packed=gzip.compress(b"<urlset/>"))
        self.assertEqual(got.body, "")
        got.unpack()
        self.assertEqual((got.body, got.packed, got.truncated), ("<urlset/>", b"", False))


class MoreSitemapsThanRead(unittest.TestCase):
    def test_the_files_left_unread_are_counted_in_words_that_fit_a_page_as_well_as_a_terminal(self) -> None:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading

        ns = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args) -> None:
                del format, args

            def do_GET(self) -> None:
                base = f"http://127.0.0.1:{self.server.server_address[1]}"
                parts = "".join(f"<sitemap><loc>{base}/part-{n}.xml</loc></sitemap>" for n in range(1, 6))
                pages = {
                    "/": ("text/html", "<!doctype html><html><head><title>Shop</title></head><body><h1>Shop</h1><p>A small page.</p></body></html>"),
                    "/robots.txt": ("text/plain", f"User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n"),
                    "/sitemap.xml": ("application/xml", f'<?xml version="1.0"?><sitemapindex {ns}>{parts}</sitemapindex>'),
                    **{f"/part-{n}.xml": ("application/xml", f'<?xml version="1.0"?><urlset {ns}><url><loc>{base}/page-{n}</loc></url></urlset>') for n in range(1, 6)},
                }
                kind, body = pages.get(self.path, ("text/plain", ""))
                data = body.encode("utf-8")
                self.send_response(200 if self.path in pages else 404)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            report = sitecheck.audit_site(f"http://127.0.0.1:{server.server_address[1]}", timeout=5, probe=False, max_sitemaps=3)
        finally:
            server.shutdown()
            server.server_close()
        check = {c["id"]: c for c in report["checks"]}["sitemap"]
        left = report["sitemaps"]["notRead"]
        self.assertGreater(left, 0)
        self.assertEqual(check["status"], "pass", check["summary"])
        self.assertIn(f"{left} more sitemap file{'s' if left != 1 else ''} not read: this check reads 3 at most.", check["summary"])
        # The same report is shown on a web page, where there is no flag to raise.
        self.assertNotIn("--", check["summary"])


class Unreachable(unittest.TestCase):
    def test_a_site_that_does_not_answer_says_so_and_stops(self) -> None:
        report = sitecheck.audit_site("http://127.0.0.1:9", timeout=2)  # the discard port: nothing listens there
        self.assertEqual(report["checks"][0]["id"], "site_reachable")
        self.assertEqual(report["checks"][0]["severity"], "critical")
        self.assertEqual(report["summary"]["verdict"], "The site did not answer, so nothing could be checked.")
        self.assertEqual({c["status"] for c in report["checks"][1:]}, {"unknown"}, "nothing is said to pass, to fail or to be missing")
        report_html.render(site=report)
        report_text.site_markdown(report)


class TurnedAway(unittest.TestCase):
    """A site whose firewall refuses the computer running the check, as many refuse a server's address (a hosted check,
    a CI runner). The site may be fine for everyone else, so a refusal is never read as a missing file."""

    @staticmethod
    def check_of(files: dict) -> dict:
        """The check of a site that answers 403 for every address but the ones in `files`."""
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args) -> None:
                del format, args

            def do_GET(self) -> None:
                status, kind, body = files.get(self.path, (403, "text/html", "<!doctype html><title>Access denied</title><h1>Access denied</h1>"))
                data = body.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            return sitecheck.audit_site(f"http://127.0.0.1:{server.server_address[1]}", timeout=5)
        finally:
            server.shutdown()
            server.server_close()

    def test_a_site_that_refuses_every_address_is_not_said_to_have_no_robots_txt_and_no_sitemap(self) -> None:
        report = self.check_of({})
        checks = {c["id"]: c for c in report["checks"]}
        self.assertEqual(report["summary"]["verdict"], "The site did not answer, so nothing could be checked.")
        self.assertEqual((checks["site_reachable"]["status"], checks["site_reachable"]["severity"]), ("fail", "critical"))
        self.assertEqual(checks["robots_txt"]["status"], "unknown")
        self.assertIn("answered 403, and the homepage did not answer either", checks["robots_txt"]["summary"])
        self.assertEqual(checks["sitemap"]["status"], "unknown")
        self.assertIn("says nothing about whether the site has one", checks["sitemap"]["summary"])
        # Nothing was read, so nothing passes, nothing else fails, and no crawler is said to be let in.
        self.assertEqual(set(checks), {"site_reachable", "robots_txt", "sitemap"})
        counts = report["summary"]["counts"]
        self.assertEqual((counts["critical"], counts["pass"], counts["info"], counts["unknown"]), (1, 0, 0, 2))
        self.assertIs(report["robots"]["known"], False)
        not_read = "robots.txt was not read, so what it says to each crawler is not known."
        markdown = report_text.site_markdown(report)
        self.assertNotIn("every crawler is allowed", markdown)
        self.assertNotIn("No sitemap found", markdown)
        self.assertIn(not_read, markdown)
        self.assertNotIn("| OAI-SearchBot |", markdown, "no table of crawlers drawn from rules nobody read")
        terminal = report_text.site_terminal(report, paint=report_text.Paint(force=False), verbose=True)
        self.assertIn(not_read, terminal)
        self.assertNotIn("allowed", terminal)
        page = report_html.render(site=report)
        self.assertIn(not_read, page)
        self.assertNotIn('<table class="crawlers">', page)

    def test_what_the_site_still_gave_is_checked_and_the_verdict_says_only_part_was(self) -> None:
        rules = "User-agent: *\nDisallow: /\n"
        report = self.check_of({"/robots.txt": (200, "text/plain", rules)})
        checks = {c["id"]: c for c in report["checks"]}
        self.assertEqual(report["summary"]["verdict"], "The homepage did not answer, so only part of the site could be checked.")
        self.assertEqual(checks["robots_txt"]["status"], "pass")
        self.assertEqual((checks["ai_search_access"]["status"], checks["ai_search_access"]["severity"]), ("fail", "high"))
        self.assertIn("OAI-SearchBot", checks["ai_search_access"]["summary"])
        self.assertEqual(checks["sitemap"]["status"], "unknown")
        self.assertNotIn("pricing_readable", checks, "no link was looked at, so no page is said to be missing")
        self.assertNotIn("llms_txt", checks)
        # The rules were read, so the crawler table is drawn from them.
        self.assertIs(report["robots"]["known"], True)
        self.assertIn("| OAI-SearchBot | Search index: ChatGPT search | **blocked** |", report_text.site_markdown(report))
        self.assertIn('<table class="crawlers">', report_html.render(site=report))

    def test_a_file_that_is_plainly_not_there_is_still_absent(self) -> None:
        report = self.check_of({"/robots.txt": (404, "text/plain", "")})
        checks = {c["id"]: c for c in report["checks"]}
        self.assertEqual((checks["robots_txt"]["status"], checks["robots_txt"]["title"]), ("pass", "No robots.txt, so every crawler is allowed"))

    def test_a_site_that_answers_keeps_the_rule_that_a_refused_robots_txt_allows_everything(self) -> None:
        home = "<!doctype html><html><head><title>Shop</title></head><body><h1>Shop</h1><p>A small page.</p></body></html>"
        report = self.check_of({"/": (200, "text/html", home)})
        checks = {c["id"]: c for c in report["checks"]}
        self.assertEqual(checks["site_reachable"]["status"], "pass")
        self.assertEqual((checks["robots_txt"]["status"], checks["robots_txt"]["title"]), ("pass", "No robots.txt, so every crawler is allowed"))
        self.assertEqual(checks["sitemap"]["title"], "No sitemap found")


if __name__ == "__main__":
    unittest.main()
