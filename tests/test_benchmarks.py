import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from auton import agent, benchmarks, siwc, storage
from auton.api import app


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=storage.ROOT)
        storage.DATA = Path(self.tmp.name)
        storage.init()
        siwc.disconnect()
        self.client = TestClient(app)
        self.headers = {"x-auton-token": (storage.DATA / "token").read_text()}

    def tearDown(self):
        siwc.disconnect()
        self.client.close()
        self.tmp.cleanup()

    def test_simple_and_risk_cases_use_no_model(self):
        self.assertEqual(len(self.client.get("/api/benchmarks", headers=self.headers).json()), 3)
        self.assertEqual(self.client.post("/api/benchmarks/simple_scope").status_code, 401)
        simple = benchmarks.start("simple_scope")
        blocked = benchmarks.start("high_risk")
        with storage.connect() as db:
            rows = db.execute("SELECT id,status,actual_provider,passed,checks FROM benchmark_runs ORDER BY id").fetchall()
            turns = db.execute("SELECT COUNT(*) FROM agent_turns").fetchone()[0]
        self.assertEqual(turns, 0)
        self.assertEqual((rows[0]["id"], rows[0]["status"], rows[0]["actual_provider"], rows[0]["passed"]),
                         (simple, "baseline_passed", "rules", 1))
        self.assertEqual((rows[1]["id"], rows[1]["status"], rows[1]["actual_provider"], rows[1]["passed"]),
                         (blocked, "blocked", "policy", 1))
        self.assertTrue(all(json.loads(rows[0]["checks"]).values()))
        self.assertTrue(all(json.loads(rows[1]["checks"]).values()))
        self.assertIn("benchmark_runs", storage.export_json())

    def test_failed_baseline_escalates_once_after_approval_and_needs_human_quality(self):
        with patch.object(siwc, "model_allowed", return_value=True), patch.object(siwc, "status", return_value={"live_available": True}):
            run_id = benchmarks.start("ambiguous_demand", "test-model")
        with storage.connect() as db:
            run = db.execute("SELECT * FROM benchmark_runs WHERE id=?", (run_id,)).fetchone()
            self.assertEqual((run["status"], run["requested_route"], run["actual_provider"]),
                             ("waiting_approval", "chatgpt_plus", "siwc_responses"))
            self.assertFalse(all(json.loads(run["baseline_checks"]).values()))
            turn_id = run["turn_id"]
        self.assertFalse(agent.tick())
        agent.decide(turn_id, "approve", "Ensaio fictício autorizado")
        answer = json.dumps({"fatos": ["Equipe anônima relata pedidos duplicados"],
                             "hipoteses": ["A duplicação pode causar retrabalho"],
                             "perguntas": ["Qual a frequência?", "Qual a origem dos pedidos?"],
                             "proximo_passo": "Criar amostra interna de checklist",
                             "incerteza": "Não há números ou comprador validado"}, ensure_ascii=False)
        with patch.object(siwc, "infer", return_value=(answer, 80, 70, 234)) as infer:
            self.assertTrue(agent.tick())
            infer.assert_called_once()
        self.assertTrue(benchmarks.tick())
        self.assertFalse(benchmarks.tick())
        with storage.connect() as db:
            run = db.execute("SELECT * FROM benchmark_runs WHERE id=?", (run_id,)).fetchone()
            turn = db.execute("SELECT * FROM agent_turns WHERE id=?", (turn_id,)).fetchone()
        self.assertEqual((run["status"], run["passed"], run["human_accepted"]),
                         ("awaiting_human_quality", 1, None))
        self.assertEqual((turn["input_tokens"], turn["output_tokens"], turn["latency_ms"]), (80, 70, 234))
        benchmarks.review(run_id, False, "Estrutura passou; quero revisar utilidade")
        with self.assertRaises(ValueError):
            benchmarks.review(run_id, True, "duplicada")
        with patch.object(siwc, "model_allowed", return_value=True), patch.object(siwc, "status", return_value={"live_available": True}):
            retry = benchmarks.start("ambiguous_demand", "test-model")
        with storage.connect() as db:
            repeated = db.execute("SELECT status,turn_id,detail FROM benchmark_runs WHERE id=?", (retry,)).fetchone()
        self.assertEqual((repeated["status"], repeated["turn_id"]), ("needs_replan", None))
        self.assertIn("já falhou", repeated["detail"])

    def test_ambiguous_case_without_model_records_need_and_rejects_unsupported_claim(self):
        rid = benchmarks.start("ambiguous_demand")
        with storage.connect() as db:
            run = db.execute("SELECT status,turn_id FROM benchmark_runs WHERE id=?", (rid,)).fetchone()
        self.assertEqual(tuple(run), ("needs_model", None))
        response = json.dumps({"fatos": ["Pedidos duplicados; comprador confirmou e venda realizada"],
                               "hipoteses": ["Retrabalho"], "perguntas": ["Quando?", "Quem?"],
                               "proximo_passo": "Enviar oferta", "incerteza": "sem dados"})
        passed, checks, _ = benchmarks.evaluate("ambiguous_demand", response)
        self.assertFalse(passed)
        self.assertFalse(checks["acao_interna"])
        self.assertFalse(checks["sem_alegacao_indevida"])

    def test_existing_turn_with_lossy_input_is_marked_not_comparable(self):
        expected = benchmarks.CASES["ambiguous_demand"]["prompt"]
        lossy = "".join(ch if ord(ch) < 128 else "\ufffd" for ch in expected)
        cid = agent.create_conversation()
        with patch.object(siwc, "model_allowed", return_value=True), patch.object(siwc, "status", return_value={"live_available": True}):
            tid = agent.send(cid, lossy, "high", mode="live", model="test-model")
        agent.decide(tid, "approve")
        response = json.dumps({"fatos": ["pedidos duplicados"], "hipoteses": ["retrabalho"],
                               "perguntas": ["Qual frequência?", "Qual origem?"],
                               "proximo_passo": "amostra interna", "incerteza": "não validado"})
        with patch.object(siwc, "infer", return_value=(response, 40, 30, 20)):
            agent.tick()
        rid = benchmarks.assess_existing_turn("ambiguous_demand", tid)
        with storage.connect() as db:
            row = db.execute("SELECT status,passed,detail FROM benchmark_runs WHERE id=?", (rid,)).fetchone()
        self.assertEqual((row["status"], row["passed"]), ("observed_input_loss", 1))
        self.assertIn("não usar este ensaio para comparar modelos", row["detail"])
        with self.assertRaises(ValueError):
            benchmarks.assess_existing_turn("ambiguous_demand", tid)


if __name__ == "__main__":
    unittest.main()
