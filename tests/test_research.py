import io
import json
import os
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

from mock_specstream import Mock  # noqa: E402

import research  # noqa: E402


class ResearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mock = Mock().__enter__()
        os.environ["SPECSTREAM_API_BASE"] = cls.mock.base

    @classmethod
    def tearDownClass(cls):
        cls.mock.__exit__(None, None, None)

    def setUp(self):
        self.mock.calls.clear()
        os.environ["SPECSTREAM_API_KEY"] = "test-key"

    def test_in_order(self):
        out = research.research(["acme pricing", "acme pricing", "", "nothing here", "nulls q"], pages=2)
        self.assertEqual([r["question"] for r in out], ["acme pricing", "nothing here", "nulls q"])
        self.assertEqual([p["url"] for p in out[0]["pages"]], ["https://example.com/1", "https://example.com/2"])
        self.assertEqual(out[0]["cost_usd"], 0.0026)
        self.assertEqual(out[1], {"question": "nothing here", "sources": [], "pages": [], "unread": [], "cost_usd": 0.0})
        self.assertEqual(out[2]["sources"][0]["title"], "")
        self.assertIsNone(out[2]["sources"][0]["published"])
        reads = [c for c in self.mock.calls if c["path"] == "/v1/extract"]
        self.assertEqual(len(reads), 2, "no read for a question with no sources")
        self.assertEqual(reads[0]["body"]["query"], "acme pricing")

    def test_parallel_on_a_pool_like_modal_map(self):
        questions = [f"question {n}" for n in range(12)] + ["busy one"]
        with ThreadPoolExecutor(max_workers=6) as pool:
            out = research.research(questions, 3, lambda qs: pool.map(research.search_one, qs),
                                    lambda urls, qs: pool.map(research.read_batch, urls, qs))
        self.assertEqual([r["question"] for r in out], questions)
        self.assertTrue(all(len(r["pages"]) == 3 for r in out))
        self.assertEqual(len([c for c in self.mock.calls if c["path"] == "/v1/web-search"]), 14, "13 searches and one 503 sent again")

    def test_blocked_pages_are_listed_unread(self):
        out = research.read_batch(["https://blocked.example/x", "https://example.com/a"])
        self.assertEqual([p["status"] for p in out["pages"]], ["blocked", "ok"])
        self.assertEqual(out["price_usd"], 0.0008)
        self.assertEqual(research.read_batch([]), {"pages": [], "price_usd": 0.0})

    def test_refused_key(self):
        os.environ["SPECSTREAM_API_KEY"] = "bad-key"
        with self.assertRaises(research.ss.SpecStreamError) as caught:
            research.research(["anything"])
        self.assertEqual(caught.exception.code, "invalid_token")

    def test_cli_writes_json_lines(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            research.main([str(HERE.parent / "questions.txt"), "--pages", "1"])
        lines = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(len(lines), 3)
        self.assertIn("3 questions, 3 pages read", err.getvalue())


class ModalAppTest(unittest.TestCase):
    def test_app_defines_its_functions(self):
        try:
            import modal
        except ImportError:
            self.skipTest("pip install -r requirements.txt to check the Modal app")
        import app

        self.assertEqual(app.app.name, "specstream-research")
        self.assertIsInstance(app.search_one, modal.Function)
        self.assertIsInstance(app.read_batch, modal.Function)
        self.assertEqual(type(app.main).__name__, "LocalEntrypoint")


if __name__ == "__main__":
    unittest.main()
