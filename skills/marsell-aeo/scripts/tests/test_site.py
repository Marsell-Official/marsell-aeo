"""The project's website builds from the repository alone, and its front page says what the examples say."""

import contextlib
import importlib.util
import io
import json
import re
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
BUILD = ROOT / "site" / "build.py"


@unittest.skipUnless(BUILD.exists(), "the skill was installed without the repository around it")
class Site(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        spec = importlib.util.spec_from_file_location("site_build", BUILD)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        cls.folder = tempfile.TemporaryDirectory()
        cls.out = Path(cls.folder.name) / "site"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            module.build(cls.out)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.folder.cleanup()

    def page(self, name: str) -> str:
        return (self.out / name).read_text(encoding="utf-8")

    PAGES = ("index.html", "getmarsell/index.html", "demo/index.html", "rivals/index.html")

    def test_every_page_has_a_share_card_and_may_be_indexed(self) -> None:
        for name in self.PAGES:
            text = self.page(name)
            self.assertIn('property="og:image" content="https://marsell-official.github.io/marsell-aeo/og.png"', text, name)
            self.assertIn('rel="canonical"', text, name)
            self.assertNotIn('<meta name="robots" content="noindex">', text, name)
        self.assertTrue((self.out / "og.png").stat().st_size > 10_000)
        sitemap = self.page("sitemap.xml")
        self.assertEqual(sitemap.count("<loc>"), 4)
        self.assertEqual(len(re.findall(r"<lastmod>\d{4}-\d{2}-\d{2}</lastmod>", sitemap)), 4, "every page carries a real date")

    def test_the_reports_are_the_tools_own(self) -> None:
        self.assertIn("What AI says when your buyers ask", self.page("getmarsell/index.html"))
        self.assertIn("Northside Coffee Roasters", self.page("demo/index.html"))
        rivals = self.page("rivals/index.html")
        for words in ("Where they are ahead of you", "harborroasters.example", "tincupcoffee.example", "Check by check"):
            self.assertIn(words, rivals)
        stored = json.loads((ROOT / "examples" / "rivals" / "northsidecoffee.example.json").read_text(encoding="utf-8"))
        day = datetime.strptime(stored["checkedAt"][:10], "%Y-%m-%d")
        self.assertIn(f"{day.day} {day:%B} {day.year}", rivals, "the page is dated by its checks, not by the day the site was built")

    def test_the_front_page_shows_the_tools_own_badge(self) -> None:
        self.assertIn('src="badge.svg" alt="AI engines: can read this site"', self.page("index.html"))
        self.assertIn("can read this site", self.page("badge.svg"), "what the badge says is what our own check found")

    def test_no_page_shows_an_address_on_the_makers_computer(self) -> None:
        for name in self.PAGES:
            for local in ("127.0.0.1", "localhost"):
                self.assertNotIn(local, self.page(name), name)
        self.assertIn("<title>AI crawl check: northsidecoffee.example</title>", self.page("demo/index.html"))

    def test_the_front_page_quotes_the_examples_as_they_are(self) -> None:
        front = self.page("index.html")
        score = json.loads((ROOT / "examples" / "getmarsell.com" / "score.json").read_text(encoding="utf-8"))["counts"]
        self.assertIn(f"<b>{score['recommended']} of {score['buyerAnswers']}</b>buyer answers recommend us", front)
        self.assertIn(f"<b>{score['factErrors']}</b>wrong facts said about us", front)
        self.assertIn(f"Recommended in {score['recommended']} of {score['buyerAnswers']} buyer answers, named in {score['named']}, cited in {score['cited']}, with {score['factErrors']} wrong facts", front)
        demo = json.loads((ROOT / "examples" / "demo-site" / "site.json").read_text(encoding="utf-8"))["summary"]["counts"]
        to_fix = demo["critical"] + demo["high"] + demo["medium"] + demo["low"]
        self.assertIn(f"{demo['critical']} critical problems and {to_fix} to fix in all", front)
        fix = []
        for name in ("northsidecoffee", "harborroasters", "tincupcoffee"):
            counts = json.loads((ROOT / "examples" / "rivals" / f"{name}.example.json").read_text(encoding="utf-8"))["summary"]["counts"]
            fix.append(counts["critical"] + counts["high"] + counts["medium"] + counts["low"])
        self.assertIn(f"It has {fix[0]} to fix, and they have {fix[1]} and {fix[2]}.", front)


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def findings(site: dict) -> list:
    return [(check["id"], check["status"], check.get("severity")) for check in site["checks"]]


RIVALS = ROOT / "examples" / "rivals" / "make.py"


@unittest.skipUnless(RIVALS.exists(), "the skill was installed without the repository around it")
class RivalsExample(unittest.TestCase):
    """The side-by-side example in the repository is what today's code finds on the three demo sites."""

    def test_the_stored_checks_match_a_fresh_check_of_each_site(self) -> None:
        module = load(RIVALS, "rivals_make")
        for (name, _), fresh in zip(module.SITES, module.checks()):
            stored = json.loads((RIVALS.parent / f"{name}.json").read_text(encoding="utf-8"))
            self.assertEqual(findings(fresh), findings(stored), "run python examples/rivals/make.py")
            self.assertEqual(stored["origin"], f"https://{name}")
            self.assertNotIn("127.0.0.1", json.dumps(fresh))


MAKE = ROOT / "examples" / "demo-site" / "make.py"


@unittest.skipUnless(MAKE.exists(), "the skill was installed without the repository around it")
class DemoExample(unittest.TestCase):
    """The failing example in the repository is what today's code finds on the demo site."""

    def test_the_stored_report_matches_a_fresh_check(self) -> None:
        fresh = load(MAKE, "demo_make").check()
        stored = json.loads((MAKE.parent / "site.json").read_text(encoding="utf-8"))
        self.assertEqual(findings(fresh), findings(stored), "run python examples/demo-site/make.py")
        self.assertEqual(fresh["summary"]["verdict"], stored["summary"]["verdict"])
        self.assertEqual(stored["origin"], "https://northsidecoffee.example")
        self.assertNotIn("127.0.0.1", json.dumps(fresh))


if __name__ == "__main__":
    unittest.main()
