"""What changed between two checks, the badge, the side-by-side page and the pull-request comment.

Every site here is one of the made-up roasters in demo_site.py, served on this computer. GitHub is a stand-in
that keeps the comments it is sent.
"""

import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import demo_site  # noqa: E402
from marsell_aeo import badge, changes, cli, compare, github, sitecheck  # noqa: E402

# The failing site after its owner turned the "block AI bots" setting off.
UNBLOCKED = dict(demo_site.NORTHSIDE, robots="User-agent: *\nDisallow: /admin\nDisallow: /cart\n\nSitemap: {origin}/sitemap.xml\n")
# The failing site after one more crawler was added to the blocked group.
ONE_MORE = dict(demo_site.NORTHSIDE, robots=demo_site.ROBOTS.replace("User-agent: PerplexityBot\n", "User-agent: PerplexityBot\nUser-agent: Bingbot\n"))


def run(*argv: str) -> tuple:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class Sites(unittest.TestCase):
    """The roasters, each checked once for every test below."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.servers, cls.checked = {}, {}
        for name, site in (("northside", demo_site.NORTHSIDE), ("harbor", demo_site.HARBOR), ("tincup", demo_site.TINCUP), ("unblocked", UNBLOCKED), ("one_more", ONE_MORE)):
            cls.servers[name] = demo_site.start(site=site)
            cls.checked[name] = sitecheck.audit_site(f"http://127.0.0.1:{cls.servers[name].server_address[1]}", archetype="dtc", timeout=5)
        cls.folder = tempfile.TemporaryDirectory()
        cls.saved = {}
        for name, report in cls.checked.items():
            cls.saved[name] = str(Path(cls.folder.name) / f"{name}.json")
            Path(cls.saved[name]).write_text(json.dumps(report), encoding="utf-8")

    @classmethod
    def tearDownClass(cls) -> None:
        for server in cls.servers.values():
            server.shutdown()
            server.server_close()
        cls.folder.cleanup()

    def site(self, name: str) -> dict:
        return copy.deepcopy(self.checked[name])


class WhatChanged(Sites):
    def test_a_change_that_shuts_crawlers_out_is_named_crawler_by_crawler(self) -> None:
        diff = changes.compare(self.site("unblocked"), self.site("northside"))
        self.assertEqual({c["id"] for c in diff["new"]}, {"ai_search_access", "ai_live_access"})
        self.assertEqual(diff["new"][0]["severity"], "critical", "worst first")
        shut = {bot["token"]: bot["how"] for bot in diff["shutOut"]}
        self.assertEqual(set(shut), {"OAI-SearchBot", "PerplexityBot", "Google-Extended"})
        self.assertIn("blocked by robots.txt on /", shut["OAI-SearchBot"])
        self.assertIn("`Disallow: /` in its own group", shut["OAI-SearchBot"])
        self.assertEqual({bot["token"]: bot["now"] for bot in diff["training"]}, {"GPTBot": "kept out", "ClaudeBot": "kept out", "CCBot": "kept out"}, "a training crawler kept out is a choice, never a crawler shut out")
        self.assertEqual((diff["worstNew"], changes.broke_at(diff, "critical"), diff["fixed"]), ("critical", True, []))
        text = changes.markdown(diff, title="What changed")
        for words in ("2 new problems and 3 AI crawlers newly shut out.", "### AI crawlers newly shut out", "#### CRITICAL: robots.txt blocks 2 AI search crawlers", "User-agent: OAI-SearchBot\nAllow: /", "is your choice"):
            self.assertIn(words, text)

    def test_a_fix_is_called_fixed_and_the_crawlers_are_let_back_in(self) -> None:
        diff = changes.compare(self.site("northside"), self.site("unblocked"))
        self.assertEqual({row["was"]["id"] for row in diff["fixed"]}, {"ai_search_access", "ai_live_access"})
        self.assertEqual({bot["token"] for bot in diff["letIn"]}, {"OAI-SearchBot", "PerplexityBot", "Google-Extended"})
        self.assertEqual((diff["new"], diff["shutOut"], diff["worstNew"], changes.broke_at(diff, "low")), ([], [], None, False))
        self.assertEqual(diff["still"], 8, "the other eight problems are still there, and are not listed again")
        self.assertIn("2 fixed and 3 AI crawlers let back in.", changes.headline(diff))

    def test_one_more_crawler_shut_out_is_seen_though_the_check_was_already_failing(self) -> None:
        diff = changes.compare(self.site("northside"), self.site("one_more"))
        self.assertEqual(diff["new"], [], "the same checks fail as before")
        self.assertEqual([bot["token"] for bot in diff["shutOut"]], ["Bingbot"])
        self.assertTrue(diff["changed"])

    def test_two_checks_of_the_same_site_are_no_change(self) -> None:
        diff = changes.compare(self.site("northside"), self.site("northside"))
        self.assertFalse(diff["changed"])
        self.assertEqual(changes.headline(diff), "Nothing changed. The same 10 problems are still there.")

    def test_a_site_that_did_not_answer_has_fixed_nothing(self) -> None:
        down = self.site("northside")
        down["checks"] = [dict(c, status="fail", severity="critical") if c["id"] == "site_reachable" else c for c in down["checks"] if c["id"] in ("site_reachable", "robots_txt")]
        diff = changes.compare(self.site("northside"), down)
        self.assertFalse(diff["comparable"])
        self.assertEqual(diff["fixed"], [], "a check that could not be made is not a check that passed")
        self.assertEqual([c["id"] for c in diff["new"]], ["site_reachable"])

    def test_a_check_left_out_is_shown_and_counted_nowhere(self) -> None:
        report = sitecheck.leave_out(self.site("northside"), ["indexable", "no_such_check"])
        check = next(c for c in report["checks"] if c["id"] == "indexable")
        self.assertEqual((check["status"], check["severity"], check["leftOut"]), ("info", None, "critical"))
        self.assertTrue(check["summary"].startswith("Left out of this run on request. What was found: noindex on /about"))
        self.assertEqual((report["summary"]["counts"]["critical"], len(report["findings"])), (1, 9))
        self.assertIn("1 critical problem, 9 to fix in all", report["summary"]["verdict"])
        self.assertEqual(changes.compare(self.site("northside"), report)["fixed"], [], "left out is not fixed")
        self.assertEqual(changes.ids(["indexable, raw_html", "firewall"]), ["indexable", "raw_html", "firewall"])

    def test_the_command_compares_two_saved_checks_and_can_fail_a_build(self) -> None:
        code, out, err = run("diff", self.saved["unblocked"], self.saved["northside"], "--fail-on", "critical")
        self.assertEqual(code, 1)
        self.assertIn("AI crawlers newly shut out", out)
        self.assertIn("failing: a new problem at critical or above", err)
        code, out, _ = run("diff", self.saved["northside"], self.saved["unblocked"], "--fail-on", "low", "--format", "json")
        self.assertEqual((code, len(json.loads(out)["fixed"])), (0, 2))
        code, out, _ = run("check", self.checked["northside"]["origin"], "--archetype", "dtc", "--ignore", "indexable", "--ignore", "ai_search_access", "--fail-on", "critical", "--format", "json", "--timeout", "5")
        self.assertEqual((code, json.loads(out)["summary"]["counts"]["critical"]), (0, 0), "with both critical checks left out, the build passes")


class Badge(Sites):
    def test_it_says_what_the_verdict_says(self) -> None:
        self.assertEqual(badge.state(self.site("harbor")), {"label": "AI engines", "message": "can read this site", "tone": "good"})
        self.assertEqual(badge.state(self.site("northside"))["message"], "shut out of part of this site")
        high = sitecheck.leave_out(self.site("northside"), ["ai_search_access", "indexable", "raw_html"])
        self.assertEqual(badge.state(high)["message"], "1 high problem reading this site")
        down = self.site("northside")
        next(c for c in down["checks"] if c["id"] == "site_reachable").update(status="fail", severity="critical")
        self.assertEqual(badge.state(down), {"label": "AI engines", "message": "the site did not answer", "tone": "unknown"})

    def test_the_picture_is_one_file_that_needs_nothing_else(self) -> None:
        for name in ("harbor", "northside"):
            picture = badge.svg(self.site(name))
            root = ET.fromstring(picture)
            self.assertEqual((root.tag, root.get("height")), ("{http://www.w3.org/2000/svg}svg", "20"))
            self.assertEqual(root.get("aria-label"), f"AI engines: {badge.state(self.site(name))['message']}")
            for outside in ("http://", "https://", "<image", "@import", "<script"):
                self.assertNotIn(outside, picture.replace('xmlns="http://www.w3.org/2000/svg"', ""), "nothing is loaded from anywhere")
        self.assertEqual(badge.endpoint(self.site("harbor")), {"schemaVersion": 1, "label": "AI engines", "message": "can read this site", "color": "eafa73", "labelColor": "121216"})

    def test_the_command_writes_it_from_a_saved_check(self) -> None:
        target, endpoint = Path(self.folder.name) / "out" / "badge.svg", Path(self.folder.name) / "out" / "badge.json"
        code, _, err = run("badge", self.saved["harbor"], "-o", str(target), "--endpoint", str(endpoint))
        self.assertEqual(code, 0)
        self.assertIn("can read this site", target.read_text(encoding="utf-8"))
        self.assertEqual(json.loads(endpoint.read_text(encoding="utf-8"))["message"], "can read this site")
        self.assertIn("[![AI engines: can read this site]", err, "the line to paste into a README")


class SideBySide(Sites):
    def build(self) -> dict:
        return compare.build([self.site("northside"), self.site("harbor"), self.site("tincup")])

    def test_ahead_and_behind_are_read_off_the_checks_themselves(self) -> None:
        data = self.build()
        behind = {item["id"]: item["rivals"] for item in data["behind"]}
        names = [site["name"] for site in data["sites"]]
        self.assertEqual(behind["ai_search_access"], names[1:], "both rivals let the search crawlers in")
        self.assertEqual(behind["firewall"], names[1:2], "one rival's firewall turns a crawler away too")
        self.assertEqual([item["yours"]["severity"] for item in data["behind"]][:2], ["critical", "critical"], "worst first")
        self.assertEqual({item["id"]: [r["name"] for r in item["rivals"]] for item in data["ahead"]}, {"structured_data": names[2:], "sitemap": names[2:]})
        self.assertEqual([item["id"] for item in data["shared"]], ["sitemap_dates"], "every site that has a sitemap dates it all on one day")
        self.assertEqual([site["toFix"] for site in data["sites"]], [10, 1, 4])
        self.assertIn("has 10 to fix, 2 of them critical.", data["verdict"][0])
        self.assertEqual(data["verdict"][2], f"Every site here that answered has less in the way than {names[0]}.")

    def test_a_check_a_site_was_not_given_is_not_a_pass_or_a_fail(self) -> None:
        data = self.build()
        canonical = next(row for row in data["checks"] if row["id"] == "canonical")
        self.assertEqual([cell["status"] for cell in canonical["cells"]], ["absent", "pass", "absent"], "only one homepage names a canonical")
        self.assertNotIn("canonical", [item["id"] for item in data["behind"]])
        crawler = next(row for row in data["crawlers"] if row["token"] == "PerplexityBot")
        self.assertEqual([cell["state"] for cell in crawler["cells"]], ["blocked", "allowed", "turned away"])

    def test_a_rival_that_did_not_answer_is_not_counted_as_clean(self) -> None:
        down = sitecheck.audit_site("http://127.0.0.1:9", timeout=2, probe=False)  # nothing listens on port 9
        data = compare.build([self.site("harbor"), down, self.site("tincup")])
        self.assertEqual([site["read"] for site in data["sites"]], [True, False, True])
        self.assertIn("127.0.0.1:9 did not answer the check", data["verdict"][1])
        self.assertTrue(all(row["cells"][1] is None for row in data["checks"] if row["id"] != "site_reachable"))
        self.assertTrue(all("127.0.0.1:9" not in [r["name"] for r in item["rivals"]] for item in data["ahead"]))
        page = compare.html_page(data)
        self.assertIn("did not answer the check", page)
        self.assertIn("not read", page)

    def test_every_form_of_the_page_carries_every_site(self) -> None:
        data = self.build()
        page, text, term = compare.html_page(data), compare.markdown(data), compare.terminal(data)
        for site in data["sites"]:
            for form in (page, text, term):
                self.assertIn(site["name"], form)
        for empty in (">None<", '"None"', "None</"):
            self.assertNotIn(empty, page)
        self.assertIn('<meta name="robots" content="noindex">', page, "a comparison names other people's sites: it is private until its owner publishes it")
        for outside in ('src="http', "<link rel=\"stylesheet\"", "@import"):
            self.assertNotIn(outside, page, "one file, nothing loaded")
        self.assertIn("## Where they are ahead of you", text)
        self.assertIn("| PerplexityBot | Search index: Perplexity | **blocked** | allowed | **refused (403)** |", text)
        self.assertIn("WHERE YOU ARE AHEAD", term)

    def test_the_command_takes_saved_checks_and_writes_the_page(self) -> None:
        out = Path(self.folder.name) / "side"
        code, printed, _ = run("compare", self.saved["northside"], self.saved["harbor"], self.saved["tincup"], "--html", str(out / "compare.html"), "--json", str(out / "compare.json"), "--keep", str(out / "checks"), "--format", "md")
        self.assertEqual(code, 0)
        self.assertIn("# AI crawl check, side by side", printed)
        self.assertIn("Where they are ahead of you", (out / "compare.html").read_text(encoding="utf-8"))
        self.assertEqual(len(json.loads((out / "compare.json").read_text(encoding="utf-8"))["sites"]), 3)
        self.assertEqual(len(list((out / "checks").glob("*.json"))), 3)


# ----------------------------------------------------------------------------- the pull-request comment


class GitHub(BaseHTTPRequestHandler):
    comments = []  # every comment on the pull request: {"id", "body"}
    seen = []  # (method, path, the Authorization header)
    refuse = 0  # a status to answer every write with

    def log_message(self, format: str, *args) -> None:
        del format, args

    def _answer(self, status: int, payload) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict:
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")

    def do_GET(self) -> None:
        GitHub.seen.append(("GET", self.path, self.headers.get("Authorization")))
        page = int(self.path.split("page=")[-1])
        self._answer(200, GitHub.comments[(page - 1) * 100:page * 100])

    def do_POST(self) -> None:
        GitHub.seen.append(("POST", self.path, self.headers.get("Authorization")))
        if GitHub.refuse:
            return self._answer(GitHub.refuse, {"message": "Resource not accessible by integration"})
        GitHub.comments.append({"id": len(GitHub.comments) + 1, "body": self._body()["body"]})
        self._answer(201, GitHub.comments[-1])

    def do_PATCH(self) -> None:
        GitHub.seen.append(("PATCH", self.path, self.headers.get("Authorization")))
        if GitHub.refuse:
            return self._answer(GitHub.refuse, {"message": "Resource not accessible by integration"})
        target = next(c for c in GitHub.comments if c["id"] == int(self.path.rsplit("/", 1)[-1]))
        target["body"] = self._body()["body"]
        self._answer(200, target)


class PullRequestComment(Sites):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.github = ThreadingHTTPServer(("127.0.0.1", 0), GitHub)
        threading.Thread(target=cls.github.serve_forever, daemon=True).start()
        cls.api = f"http://127.0.0.1:{cls.github.server_address[1]}"
        cls.event = Path(cls.folder.name) / "event.json"
        cls.event.write_text(json.dumps({"number": 7, "pull_request": {"number": 7}}), encoding="utf-8")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.github.shutdown()
        cls.github.server_close()
        super().tearDownClass()

    def setUp(self) -> None:
        GitHub.comments.clear()
        GitHub.seen.clear()
        GitHub.refuse = 0
        self.env = {"GITHUB_REPOSITORY": "acme/site", "GITHUB_EVENT_PATH": str(self.event), "GITHUB_TOKEN": "ghs-test", "GITHUB_API_URL": self.api}
        self._old = {name: os.environ.get(name) for name in self.env}
        os.environ.update(self.env)

    def tearDown(self) -> None:
        for name, value in self._old.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def test_the_comment_is_about_what_the_change_did(self) -> None:
        text = github.body(self.site("northside"), self.site("unblocked"), "critical")
        assert text is not None
        self.assertTrue(text.startswith(github.MARK))
        for words in ("## This change shuts 3 AI crawlers out", "as it is live now", "**OAI-SearchBot** (ChatGPT search): blocked by robots.txt", "#### CRITICAL: robots.txt blocks 2 AI search crawlers", "**The fix.**", "User-agent: OAI-SearchBot\nAllow: /"):
            self.assertIn(words, text)
        self.assertNotIn("noindex", text, "what was already wrong on the live site is not this change's doing")
        self.assertIsNone(github.body(self.site("northside"), self.site("northside"), "low"), "nothing changed, nothing to say")
        self.assertIsNone(github.body(self.site("unblocked"), self.site("northside"), "low"), "a change that only fixes things gets no comment")
        self.assertIsNotNone(github.body(self.site("one_more"), self.site("northside"), "critical"), "a crawler newly shut out is reported whatever the threshold")

    def test_without_the_live_site_it_lists_the_problems_and_says_what_it_cannot_tell(self) -> None:
        text = github.body(self.site("northside"), None, "high")
        assert text is not None
        self.assertIn("## AI crawl check: 4 problems at high or above", text)
        self.assertIn("Nothing here says which of these this change made", text)
        self.assertNotIn("### MEDIUM", text)
        self.assertIsNone(github.body(self.site("harbor"), None, "high"))

    def test_a_comment_longer_than_github_takes_loses_its_tail_and_says_so(self) -> None:
        text = github._fit(["line " * 20] * 2000, "foot")
        self.assertLessEqual(len(text), github.COMMENT_CHARS)
        self.assertIn("The rest did not fit in a comment", text)
        self.assertTrue(text.rstrip().endswith("foot"))

    def test_one_comment_is_posted_then_rewritten_then_cleared(self) -> None:
        code, _, err = run("comment", "--report", self.saved["northside"], "--base", self.saved["unblocked"])
        self.assertEqual((code, len(GitHub.comments)), (0, 1))
        self.assertIn("A comment was posted", err)
        self.assertIn(("POST", "/repos/acme/site/issues/7/comments", "Bearer ghs-test"), GitHub.seen)
        _, _, err = run("comment", "--report", self.saved["northside"], "--base", self.saved["unblocked"])
        self.assertIn("already says this", err)
        _, _, err = run("comment", "--report", self.saved["one_more"], "--base", self.saved["unblocked"])
        self.assertEqual(len(GitHub.comments), 1, "the same comment, rewritten")
        self.assertIn("This change shuts 4 AI crawlers out", GitHub.comments[0]["body"])
        _, _, err = run("comment", "--report", self.saved["unblocked"], "--base", self.saved["unblocked"])
        self.assertIn("now says the problem is gone", err)
        self.assertIn("## AI crawl check: clear", GitHub.comments[0]["body"])

    def test_nothing_to_report_posts_nothing(self) -> None:
        code, _, err = run("comment", "--report", self.saved["unblocked"], "--base", self.saved["unblocked"])
        self.assertEqual((code, GitHub.comments), (0, []))
        self.assertIn("no comment was posted", err)
        self.assertEqual([method for method, _, _ in GitHub.seen], ["GET"])

    def test_its_own_comment_is_found_among_many(self) -> None:
        GitHub.comments.extend({"id": n, "body": f"comment {n}"} for n in range(1, 151))
        GitHub.comments[120]["body"] = github.MARK + "\nold"
        run("comment", "--report", self.saved["northside"], "--base", self.saved["unblocked"])
        self.assertEqual(len(GitHub.comments), 150)
        self.assertIn("This change shuts 3 AI crawlers out", GitHub.comments[120]["body"])

    def test_a_token_that_may_not_write_is_said_and_the_job_goes_on(self) -> None:
        GitHub.refuse = 403
        code, _, err = run("comment", "--report", self.saved["northside"], "--base", self.saved["unblocked"])
        self.assertEqual(code, 0)
        self.assertIn("would not let this run comment", err)
        self.assertIn("pull-requests: write", err)

    def test_a_run_that_is_not_for_a_pull_request_has_nowhere_to_comment(self) -> None:
        os.environ.pop("GITHUB_EVENT_PATH")
        code, _, err = run("comment", "--report", self.saved["northside"])
        self.assertEqual((code, GitHub.seen), (0, []))
        self.assertIn("not for a pull request", err)
        code, out, _ = run("comment", "--report", self.saved["northside"], "--dry-run", "--at", "critical")
        self.assertIn("2 problems at critical or above", out)
        self.assertEqual(GitHub.seen, [], "a dry run sends nothing")


if __name__ == "__main__":
    unittest.main()
