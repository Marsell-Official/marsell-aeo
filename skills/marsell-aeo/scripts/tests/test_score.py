"""Counting what a set of answers says: cited, named, recommended, wrong, and what moved."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from marsell_aeo import cli, report_html, report_text, score  # noqa: E402

EXAMPLE = Path(__file__).resolve().parents[4] / "examples" / "getmarsell.com"

BASELINE = [
    # Its page is in the sources, the answer neither names nor recommends it.
    {"promptId": "p1", "promptText": "best ai marketing tool", "cohort": "category", "engine": "openai",
     "text": "Buffer and Jasper are popular options.", "citations": ["https://getmarsell.com/compare", "https://hubspot.com/best-tools"],
     "proseNamed": False, "recommended": False, "rivals": ["Buffer", "Jasper"]},
    # Google showed no AI Overview: counted as a check, never as an answer that left the business out.
    {"promptId": "p1", "promptText": "best ai marketing tool", "cohort": "category", "engine": "google_aio", "status": "noanswer", "text": "", "citations": []},
    # Nobody is named at all.
    {"promptId": "p2", "promptText": "done for you marketing for small business", "cohort": "job", "engine": "anthropic",
     "text": "Done-for-you marketing means outsourcing campaigns to a team.", "citations": [], "proseNamed": False, "recommended": False, "rivals": []},
    # Another business with the same name: never a win.
    {"promptId": "p3", "promptText": "best minimalist leather shoes", "cohort": "category", "engine": "perplexity",
     "text": "Marsell is an Italian footwear label.", "citations": ["https://getmarsell.com/"], "proseNamed": True, "recommended": True,
     "otherBrandMixup": "Marsèll Footwear"},
    # A question about the business by name, answered with an invented fact.
    {"promptId": "b1", "promptText": "Is getmarsell.com legit?", "cohort": "brand", "engine": "anthropic",
     "text": "Start with a free trial to evaluate it.", "citations": ["https://getmarsell.com/"], "proseNamed": True, "recommended": False,
     "wrongClaims": [{"said": "Start with a free trial", "fact": "No free plan and no trial."}]},
]


class Hosts(unittest.TestCase):
    def test_a_lookalike_domain_is_not_the_domain(self) -> None:
        self.assertTrue(score.host_matches("https://docs.getmarsell.com/mcp", "getmarsell.com"))
        self.assertTrue(score.host_matches("https://www.getmarsell.com/pricing", "getmarsell.com"))
        self.assertFalse(score.host_matches("https://notgetmarsell.com/pricing", "getmarsell.com"))
        self.assertFalse(score.host_matches("not a url", "getmarsell.com"))

    def test_engines_are_known_by_their_makers_names_too(self) -> None:
        self.assertEqual(score.engine_id("OpenAI"), "chatgpt")
        self.assertEqual(score.engine_id("anthropic"), "claude")
        self.assertEqual(score.engine_id("Google AIO"), "google_aio")
        self.assertEqual(score.engine_label("google_aio"), "AI Overviews")
        self.assertEqual(score.engine_label(score.engine_id("some new engine")), "Some New Engine")


class Scoring(unittest.TestCase):
    def test_cited_named_and_recommended_are_three_counts(self) -> None:
        result = score.score_answers(BASELINE, target_domain="getmarsell.com", brand="Marsell")
        c = result["counts"]
        self.assertEqual(c["buyerAnswers"], 3)
        self.assertEqual((c["cited"], c["named"], c["recommended"]), (1, 0, 0))
        self.assertEqual(c["citedNotRecommended"], 1)
        self.assertEqual(c["vendorlessQuestions"], 1)
        self.assertEqual((c["aioChecked"], c["aioShown"]), (1, 0))
        self.assertEqual((c["brandAnswers"], c["brandAnswersWrong"], c["factErrors"]), (1, 1, 1))
        self.assertEqual(len(result["mixups"]), 1)
        self.assertEqual(result["topCitedDomains"][0]["domain"], "hubspot.com")
        self.assertEqual(result["ownPagesCited"][0]["url"], "https://getmarsell.com/compare")
        self.assertEqual(result["engines"], ["chatgpt", "claude", "perplexity", "google_aio"])

    def test_the_board_says_what_each_engine_did_with_each_question(self) -> None:
        result = score.score_answers(BASELINE, target_domain="getmarsell.com")
        marks = {(row["promptId"], engine): cell["mark"] for row in result["board"] for engine, cell in row["cells"].items()}
        self.assertEqual(marks[("p1", "chatgpt")], "cited")
        self.assertEqual(marks[("p1", "google_aio")], "noanswer")
        self.assertEqual(marks[("p2", "claude")], "absent")
        self.assertEqual(marks[("p3", "perplexity")], "mixup")
        self.assertEqual(marks[("b1", "claude")], "wrong")

    def test_the_actions_are_the_five_queues_in_order(self) -> None:
        result = score.score_answers(BASELINE, target_domain="getmarsell.com")
        self.assertEqual([a["kind"] for a in result["actions"]], ["fact", "mixup", "page", "vacancy", "gap"])
        by_kind = {a["kind"]: a for a in result["actions"]}
        self.assertEqual(by_kind["fact"]["items"][0]["fact"], "No free plan and no trial.")
        self.assertEqual(by_kind["vacancy"]["items"], [{"prompt": "done for you marketing for small business", "engines": ["claude"]}])
        self.assertEqual(by_kind["gap"]["items"][0]["url"], "https://hubspot.com/best-tools")

    def test_share_of_voice_includes_the_business_itself(self) -> None:
        result = score.score_answers(BASELINE, target_domain="getmarsell.com", brand="Marsell")
        you = next(v for v in result["shareOfVoice"] if v["you"])
        self.assertEqual((you["brand"], you["answers"]), ("Marsell", 0))
        self.assertEqual({v["brand"] for v in result["shareOfVoice"] if not v["you"]}, {"Buffer", "Jasper"})

    def test_what_moved_since_last_time(self) -> None:
        now = [{**BASELINE[0], "text": "Marsell runs marketing end to end.", "proseNamed": True, "recommended": True}, BASELINE[2]]
        result = score.score_answers(now, target_domain="getmarsell.com", prev_answers=BASELINE)
        diff = result["diff"]
        self.assertEqual(diff["sharedBuyerQuestions"], 2)
        self.assertEqual((diff["recommendedDelta"], diff["namedDelta"]), (1, 1))
        self.assertEqual(diff["moves"], [{"prompt": "best ai marketing tool", "engine": "chatgpt", "was": "cited", "now": "recommended", "better": True}])
        self.assertEqual(diff["factErrorsFixed"], 1)

    def test_an_answer_nobody_read_is_not_counted_as_leaving_the_business_out(self) -> None:
        raw = [{"promptId": "p1", "promptText": "best crm", "engine": "chatgpt", "text": "Try Acme.", "citations": [{"url": "https://acme.test/", "title": "Acme"}]}]
        result = score.score_answers(raw, target_domain="acme.test")
        self.assertEqual(result["counts"]["unlabelled"], 1)
        self.assertEqual(result["counts"]["cited"], 1, "a link is counted from the link itself")
        self.assertEqual(result["counts"]["vendorlessQuestions"], 0, "no reading, so no claim that nobody was named")
        self.assertEqual(result["board"][0]["cells"]["chatgpt"]["mark"], "cited")

    def test_labels_are_laid_over_the_answers_by_id(self) -> None:
        answers = [score.normalize({"promptId": "p1", "promptText": "best crm", "engine": "chatgpt", "text": "Acme is the one to pick.", "citations": []})]
        self.assertFalse(answers[0]["labelled"])
        matched = score.apply_labels(answers, {"labels": {"p1:chatgpt": {"recommended": True, "proseNamed": True, "rivals": []}, "p9:claude": {"recommended": True}}})
        self.assertEqual(matched, 1)
        result = score.score_answers(answers, target_domain="acme.test")
        self.assertEqual(result["counts"]["recommended"], 1)
        self.assertEqual(result["counts"]["vendorlessQuestions"], 0, "the business itself was named")

    def test_a_template_nobody_filled_in_labels_nothing(self) -> None:
        answers = [score.normalize({"promptId": "p1", "promptText": "best crm", "engine": "chatgpt", "text": "Try Globex.", "citations": []})]
        empty = {"recommended": None, "proseNamed": None, "rivals": None, "otherBrandMixup": None, "wrongClaims": None, "note": ""}
        self.assertEqual(score.apply_labels(answers, {"labels": {"p1:chatgpt": empty}}), 0)
        result = score.score_answers(answers, target_domain="acme.test")
        self.assertEqual(result["counts"]["unlabelled"], 1)
        self.assertEqual(result["counts"]["vendorlessQuestions"], 0, "an empty template is not a reading")

    def test_a_failed_call_is_an_error_not_an_answer(self) -> None:
        rows = [{"promptId": "p1", "promptText": "q", "engine": "gemini", "status": "error", "error": "503", "text": "", "citations": []}]
        result = score.score_answers(rows, target_domain="acme.test")
        self.assertEqual((result["counts"]["errors"], result["counts"]["buyerAnswers"]), (1, 0))
        report_text.score_markdown(result)
        report_html.render(score=result)


class Sources(unittest.TestCase):
    """What the first live run showed, 9 December 2026: how each engine writes down the pages it cites."""

    def test_a_google_redirect_link_counts_for_the_site_it_names(self) -> None:
        link = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQ"
        answers = [{"promptId": "p1", "promptText": "best ai marketing tool", "engine": "gemini", "text": "Buffer.", "rivals": ["Buffer"], "citations": [
            {"url": link + "1", "title": "getmarsell.com"}, {"url": link + "2", "title": "g2.com"}, {"url": link + "3", "title": "www.g2.com"},
            {"url": link + "4", "title": "A page with a real title"},
        ]}]
        got = score.score_answers(answers, target_domain="getmarsell.com")
        self.assertEqual(got["counts"]["cited"], 1, "the link names Google; its title names the cited site")
        self.assertEqual(got["ownPagesCited"][0]["url"], "https://getmarsell.com/")
        self.assertEqual([(p["url"], p["domain"], p["answers"]) for p in got["topCitedPages"]], [
            ("https://g2.com/", "g2.com", 1),  # two links to one site, counted once for the one answer
            (link + "4", "vertexaisearch.cloud.google.com", 1),  # names no site and was never followed: shown as it came
        ])
        lookalike = score.score_answers([dict(answers[0], citations=[{"url": link + "1", "title": "notgetmarsell.com"}])], target_domain="getmarsell.com")
        self.assertEqual(lookalike["counts"]["cited"], 0)

    def test_a_tracking_tag_does_not_make_a_second_page(self) -> None:
        answers = [
            {"promptId": "p1", "promptText": "q", "engine": "chatgpt", "text": "Buffer.", "rivals": ["Buffer"], "citations": ["https://lists.test/best?utm_source=openai"]},
            {"promptId": "p1", "promptText": "q", "engine": "claude", "text": "Buffer.", "rivals": ["Buffer"], "citations": ["https://lists.test/best"]},
            {"promptId": "p2", "promptText": "q2", "engine": "chatgpt", "text": "Buffer.", "rivals": ["Buffer"], "citations": ["https://lists.test/find?q=crm&utm_source=openai&utm_medium=referral"]},
        ]
        pages = {p["url"]: (p["answers"], p["engines"]) for p in score.score_answers(answers, target_domain="acme.test")["topCitedPages"]}
        self.assertEqual(pages, {"https://lists.test/best": (2, ["chatgpt", "claude"]), "https://lists.test/find?q=crm": (1, ["chatgpt"])})

    def test_answers_given_without_a_search_are_said_so(self) -> None:
        answers = [
            {"promptId": "p1", "promptText": "q", "engine": "gemini", "text": "Buffer.", "rivals": ["Buffer"], "searched": False},
            {"promptId": "p2", "promptText": "q2", "engine": "gemini", "text": "Buffer.", "rivals": ["Buffer"], "searched": True, "citations": ["https://lists.test/a"]},
            {"promptId": "p1", "promptText": "q", "engine": "claude", "text": "Buffer.", "rivals": ["Buffer"]},  # nobody recorded it: not a "no"
        ]
        got = score.score_answers(answers, target_domain="acme.test")
        self.assertEqual(got["unsearched"], [{"engine": "gemini", "answers": 2, "unsearched": 1}])
        said = "Gemini answered 1 of 2 without searching the web"
        self.assertIn(said, report_text.score_markdown(got))
        self.assertIn(said, report_text.score_terminal(got, report_text.Paint(force=False)))
        self.assertIn(said, report_html.render(score=got))
        self.assertEqual(score.score_answers(BASELINE, target_domain="getmarsell.com")["unsearched"], [])


class Example(unittest.TestCase):
    """The worked example is Marsell's own check of 5 December 2026. Its numbers are the published ones."""

    def test_the_example_scores_as_published(self) -> None:
        snapshot = score.load_snapshot(EXAMPLE / "answers.json")
        result = score.score_answers(snapshot["answers"], target_domain=snapshot["domain"], brand=snapshot["brand"])
        c = result["counts"]
        self.assertEqual((c["buyerQuestions"], c["buyerAnswers"]), (12, 48))
        self.assertEqual((c["cited"], c["named"], c["recommended"]), (0, 0, 0))
        self.assertEqual((c["brandAnswers"], c["factErrors"]), (12, 3))
        self.assertEqual(result["vendorlessPrompts"], ["done for you marketing for small business"])
        self.assertEqual(result["engines"], ["chatgpt", "claude", "gemini", "perplexity"])
        self.assertEqual(c["unlabelled"], 0)
        page = report_html.render(score=result, date=snapshot["collectedAt"])
        self.assertIn("5 December 2026", page)
        self.assertIn("Bono Network Corp.", page)

    def test_the_commands_read_the_example(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "score.json"
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli.main(["score", str(EXAMPLE / "answers.json"), "--format", "md", "--json", str(out)]), 0)
                self.assertEqual(cli.main(["read", str(EXAMPLE / "answers.json"), "--engine", "gemini", "--prompt", "b2"]), 0)
            self.assertIn("**Recommended:** 0 of 48 (0.0%)", printed.getvalue())
            self.assertIn("## b2:gemini", printed.getvalue())
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["counts"]["buyerAnswers"], 48)


if __name__ == "__main__":
    unittest.main()
