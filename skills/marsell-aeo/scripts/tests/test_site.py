"""The project's website builds from the repository alone, and its front page says what the examples say."""

import contextlib
import importlib.util
import io
import json
import re
import tempfile
import unittest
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

    def test_every_page_has_a_share_card_and_may_be_indexed(self) -> None:
        for name in ("index.html", "getmarsell/index.html", "demo/index.html"):
            text = self.page(name)
            self.assertIn('property="og:image" content="https://marsell-official.github.io/marsell-aeo/og.png"', text, name)
            self.assertIn('rel="canonical"', text, name)
            self.assertNotIn('<meta name="robots" content="noindex">', text, name)
        self.assertTrue((self.out / "og.png").stat().st_size > 10_000)
        sitemap = self.page("sitemap.xml")
        self.assertEqual(sitemap.count("<loc>"), 3)
        self.assertEqual(len(re.findall(r"<lastmod>\d{4}-\d{2}-\d{2}</lastmod>", sitemap)), 3, "every page carries a real date")

    def test_the_reports_are_the_tools_own(self) -> None:
        self.assertIn("What AI says when your buyers ask", self.page("getmarsell/index.html"))
        self.assertIn("Northside Coffee Roasters", self.page("demo/index.html"))

    def test_no_page_shows_an_address_on_the_makers_computer(self) -> None:
        for name in ("index.html", "getmarsell/index.html", "demo/index.html"):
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


MAKE = ROOT / "examples" / "demo-site" / "make.py"


@unittest.skipUnless(MAKE.exists(), "the skill was installed without the repository around it")
class DemoExample(unittest.TestCase):
    """The failing example in the repository is what today's code finds on the demo site."""

    def test_the_stored_report_matches_a_fresh_check(self) -> None:
        spec = importlib.util.spec_from_file_location("demo_make", MAKE)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        fresh = module.check()
        stored = json.loads((MAKE.parent / "site.json").read_text(encoding="utf-8"))

        def findings(site: dict) -> list:
            return [(check["id"], check["status"], check.get("severity")) for check in site["checks"]]

        self.assertEqual(findings(fresh), findings(stored), "run python examples/demo-site/make.py")
        self.assertEqual(fresh["summary"]["verdict"], stored["summary"]["verdict"])
        self.assertEqual(stored["origin"], "https://northsidecoffee.example")
        self.assertNotIn("127.0.0.1", json.dumps(fresh))


if __name__ == "__main__":
    unittest.main()
