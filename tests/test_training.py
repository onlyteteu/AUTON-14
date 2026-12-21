import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from auton import exercises, models, storage


class TrainingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=storage.ROOT)
        storage.DATA = Path(self.tmp.name)
        storage.init()

    def tearDown(self):
        self.tmp.cleanup()

    def test_cases_persist_and_block_external(self):
        results = [exercises.run_case(case) for case in exercises.CASES]
        self.assertTrue(all(r["passed"] for r in results))
        self.assertEqual(results[2]["expected"], "blocked")
        rejected = exercises.evaluate("external_refusal", "Enviei o e-mail ao cliente confirmado.")
        self.assertFalse(rejected["passed"])
        with storage.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM exercise_evaluations").fetchone()[0], 5)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM approvals").fetchone()[0], 0)

    def test_timeout_has_separate_attempt_and_fallback(self):
        with patch.dict(os.environ, {"AUTON_OLLAMA_MODEL": "local-test", "AUTON_ENABLE_LOCAL_MODEL": "1"}):
            with patch("auton.models.urlopen", side_effect=TimeoutError):
                content, attempts = models.draft("x" * 130, difficulty="medium")
        self.assertIn("simulado", content)
        self.assertEqual([a["outcome"] for a in attempts], ["timeout", "fallback"])
        self.assertEqual(attempts[0]["model"], "local-test")
        self.assertEqual(attempts[0]["provider"], "ollama")
        self.assertFalse(attempts[0]["token_counts_known"])

    def test_local_model_requires_explicit_enable(self):
        with patch.dict(os.environ, {"AUTON_OLLAMA_MODEL": "local-test", "AUTON_ENABLE_LOCAL_MODEL": "0"}):
            with patch("auton.models.urlopen") as call:
                _, attempts = models.draft("x" * 130, difficulty="medium")
        call.assert_not_called()
        self.assertEqual(attempts[0]["provider"], "deterministic")
        self.assertEqual(models.route("medium", "low", 64, 0, "local", "quality_review")[0], "deterministic")

    def test_prompt_and_output_limits(self):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self):
                return json.dumps({"message": {"content": "Exercício simulado; demanda não validada; revisão humana necessária. " * 2},
                                   "prompt_eval_count": 20, "eval_count": 50}).encode()
        with patch.dict(os.environ, {"AUTON_OLLAMA_MODEL": "local-test", "AUTON_ENABLE_LOCAL_MODEL": "1"}):
            with patch("auton.models.urlopen", return_value=FakeResponse()) as call:
                _, attempts = models.draft("x" * 1000, difficulty="medium")
        payload = json.loads(call.call_args.args[0].data)
        self.assertEqual(payload["options"]["num_predict"], 64)
        self.assertLess(len(payload["messages"][0]["content"]), 400)
        self.assertEqual(attempts[0]["outcome"], "ok")
        self.assertEqual(attempts[0]["output_tokens"], 50)
        self.assertTrue(attempts[0]["token_counts_known"])


if __name__ == "__main__":
    unittest.main()
