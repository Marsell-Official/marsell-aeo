"""Asking the engines, against a stand-in for OpenRouter that runs on this computer. No call here costs anything.

The answer it sends back has the shape of an OpenRouter chat completion with web search on: the text in
choices[0].message.content, each cited page as a url_citation annotation, the price in usage.cost. The refusal
is the body OpenRouter sends when an account's allowed providers leave a model out.
"""

import contextlib
import io
import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from marsell_aeo import ask, cli  # noqa: E402

PROMPTS = {"brand": "Acme", "domain": "acme.test", "facts": ["No free plan."], "prompts": [
    {"id": "p1", "text": "best invoicing tool for freelancers", "cohort": "category"},
    {"id": "b1", "text": "What is acme.test?", "cohort": "brand"},
]}


def completion(model: str, text: str) -> dict:
    return {
        "id": "gen-1", "model": model,
        "choices": [{"message": {"role": "assistant", "content": text, "annotations": [
            {"type": "url_citation", "url_citation": {"url": "https://acme.test/pricing", "title": "Acme pricing"}},
            {"type": "url_citation", "url_citation": {"url": "https://lists.test/best-invoicing", "title": "10 best invoicing tools"}},
            {"type": "url_citation", "url_citation": {"url": "https://acme.test/pricing", "title": "Acme pricing"}},
        ]}}],
        "usage": {"prompt_tokens": 900, "completion_tokens": 200, "cost": 0.0125},
    }


class Stub(BaseHTTPRequestHandler):
    seen = []  # every request body, in order
    trouble = {}  # model -> list of statuses to answer with before answering properly

    def log_message(self, format: str, *args) -> None:
        del format, args

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Stub.seen.append({"path": self.path, "auth": self.headers.get("Authorization"), "body": body})
        model = body["model"]
        queue = Stub.trouble.get(model) or []
        if queue:
            status = queue.pop(0)
            payload = {"error": {"message": "No allowed providers are available for the selected model.", "code": status}}
        elif model == "perplexity/sonar":
            status, payload = 200, {"model": model, "choices": [{"message": {"content": "Acme and Billy are common picks."}}], "citations": ["https://lists.test/best-invoicing"], "usage": {"cost": 0.005}}
        else:
            status, payload = 200, completion(model + "-2026-11-01", "Most freelancers pick Billy. Acme is an option.")
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Asking(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}/api/v1"
        cls._sleep = ask.time.sleep
        ask.time.sleep = lambda *_: None  # the wait before a second try

    @classmethod
    def tearDownClass(cls) -> None:
        ask.time.sleep = cls._sleep
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        Stub.seen.clear()
        Stub.trouble.clear()
        self.folder = tempfile.TemporaryDirectory()
        self.out = Path(self.folder.name) / "answers.json"

    def tearDown(self) -> None:
        self.folder.cleanup()

    def run_all(self, **kwargs) -> dict:
        return ask.run(PROMPTS, list(ask.ENGINES), "sk-test", self.out, base_url=self.base, **kwargs)

    def test_every_question_goes_to_every_engine_with_its_own_search(self) -> None:
        result = self.run_all()
        self.assertEqual((result["asked"], result["answered"], result["errors"]), (8, 8, []))
        self.assertAlmostEqual(result["costUsd"], 6 * 0.0125 + 2 * 0.005)
        by_model = {}
        for request in Stub.seen:
            self.assertEqual(request["path"], "/api/v1/chat/completions")
            self.assertEqual(request["auth"], "Bearer sk-test")
            self.assertEqual(request["body"]["usage"], {"include": True})
            self.assertEqual(len(request["body"]["messages"]), 1, "the question alone, as a buyer would type it")
            by_model.setdefault(request["body"]["model"], []).append(request["body"])
        self.assertEqual(set(by_model), {ask.ENGINES[e]["model"] for e in ask.ENGINES})
        self.assertEqual(by_model["openai/gpt-6-luna"][0]["plugins"], [{"id": "web", "engine": "native", "max_results": 5}])
        self.assertNotIn("plugins", by_model["perplexity/sonar"][0], "Sonar searches by itself")

    def test_the_file_holds_text_sources_model_and_cost_and_no_verdict(self) -> None:
        self.run_all()
        saved = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual((saved["brand"], saved["domain"], saved["facts"]), ("Acme", "acme.test", ["No free plan."]))
        rows = {row["id"]: row for row in saved["answers"]}
        row = rows["p1:chatgpt"]
        self.assertEqual(row["text"], "Most freelancers pick Billy. Acme is an option.")
        self.assertEqual([c["url"] for c in row["citations"]], ["https://acme.test/pricing", "https://lists.test/best-invoicing"], "each source once")
        self.assertEqual(row["model"], "openai/gpt-6-luna-2026-11-01", "the model that answered, as the provider names it")
        self.assertEqual((row["status"], row["surface"], row["cohort"], row["costUsd"]), ("answered", "api", "category", 0.0125))
        self.assertEqual(rows["b1:perplexity"]["citations"], [{"url": "https://lists.test/best-invoicing"}])
        for key in ("recommended", "proseNamed", "rivals", "wrongClaims"):
            self.assertNotIn(key, row, "what an answer means is read by a person or a model, never guessed here")

    def test_a_busy_upstream_gets_one_more_try_and_a_refusal_gets_none(self) -> None:
        Stub.trouble["google/gemini-3.8-flash"] = [503, 503, 503]
        Stub.trouble["perplexity/sonar"] = [404, 404]
        result = self.run_all(parallel=1)
        errors = {row["id"]: row["error"] for row in result["errors"]}
        self.assertEqual(set(errors), {"p1:gemini", "p1:perplexity", "b1:perplexity"}, "p1:gemini failed twice; b1:gemini failed once, then answered")
        self.assertIn("404: No allowed providers", errors["p1:perplexity"])
        self.assertEqual(sum(1 for r in Stub.seen if r["body"]["model"] == "perplexity/sonar"), 2, "a refusal is not sent again")

    def test_a_second_run_asks_only_what_is_missing(self) -> None:
        Stub.trouble["anthropic/claude-sonnet-5.5"] = [401, 401]
        first = self.run_all()
        self.assertEqual(len(first["errors"]), 2)
        Stub.seen.clear()
        second = self.run_all()
        self.assertEqual((second["asked"], second["answered"], second["errors"]), (2, 8, []))
        self.assertEqual({r["body"]["model"] for r in Stub.seen}, {"anthropic/claude-sonnet-5.5"})

    def test_nothing_is_sent_without_a_yes_or_without_a_key(self) -> None:
        prompts = Path(self.folder.name) / "prompts.json"
        prompts.write_text(json.dumps(PROMPTS), encoding="utf-8")
        said = io.StringIO()
        args = ["ask", str(prompts), "-o", str(self.out), "--base-url", self.base, "--key-env", "AEO_TEST_KEY"]
        with contextlib.redirect_stderr(said), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(args + ["--dry-run"]), 0)
            self.assertEqual(cli.main(args + ["--yes"]), 2, "no key in the environment")
            ask.os.environ["AEO_TEST_KEY"] = "sk-test"
            try:
                self.assertEqual(cli.main(args), 0, "not a terminal and no --yes: the plan is shown and nothing goes")
                self.assertEqual(Stub.seen, [])
                self.assertEqual(cli.main(args + ["--yes", "--engines", "claude,perplexity", "--model", "claude=anthropic/claude-opus-5.5"]), 0)
            finally:
                del ask.os.environ["AEO_TEST_KEY"]
        self.assertIn("2 questions x 4 engines = 8 answers", said.getvalue())
        self.assertIn("paid call", said.getvalue())
        self.assertEqual(sorted({r["body"]["model"] for r in Stub.seen}), ["anthropic/claude-opus-5.5", "perplexity/sonar"])
        self.assertIn("$0.0350", said.getvalue(), "2 x 0.0125 + 2 x 0.005, as the provider reported it")


class Reading(unittest.TestCase):
    def test_an_answer_with_parts_and_no_sources_is_read(self) -> None:
        got = ask.read_answer({"choices": [{"message": {"content": [{"type": "text", "text": "Hello "}, {"type": "text", "text": "there."}]}}]})
        self.assertEqual(got, {"text": "Hello there.", "citations": [], "model": "", "costUsd": None})
        self.assertEqual(ask.read_answer({})["text"], "")

    def test_prompts_may_be_a_bare_list(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "p.json"
            path.write_text(json.dumps(["best crm", {"text": "is acme legit", "cohort": "Brand"}]), encoding="utf-8")
            loaded = ask.load_prompts(path)
            self.assertEqual(loaded["prompts"], [{"id": "p1", "text": "best crm", "cohort": "category"}, {"id": "p2", "text": "is acme legit", "cohort": "brand"}])
            path.write_text("[]", encoding="utf-8")
            with self.assertRaises(ask.AskError):
                ask.load_prompts(path)


if __name__ == "__main__":
    unittest.main()
