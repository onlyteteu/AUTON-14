import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from auton import production, storage
from auton.api import app


class ProductionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=storage.ROOT)
        storage.DATA = Path(self.tmp.name)
        storage.init()

    def tearDown(self):
        self.tmp.cleanup()

    def test_handoffs_guide_build_evaluate_and_review(self):
        first = production.add_demand("Demanda A", "Descrição breve de um processo manual.")
        second = production.add_demand("Demanda B", "Descrição mais completa de uma necessidade operacional que requer triagem, escopo, amostra e validação antes de qualquer oferta. A equipe relata retrabalho frequente.", "owner_supplied", "Informada pelo proprietário")
        rid = production.start()
        for _ in range(6):
            self.assertTrue(production.tick(rid))
        self.assertFalse(production.tick(rid))
        with storage.connect() as db:
            run = db.execute("SELECT * FROM production_runs WHERE id=?", (rid,)).fetchone()
            self.assertEqual(run["selected_demand_id"], second)
            self.assertEqual(run["status"], "waiting_review")
            self.assertIn("Lacunas:", run["guide"])
            self.assertIn("Checklist:", run["artifact"])
            self.assertIn("1. Confirmar", run["artifact"])
            roles = [r[0] for r in db.execute("SELECT role FROM role_handoffs WHERE run_id=? ORDER BY id", (rid,))]
            self.assertEqual(roles, ["coletor", "curador", "planejador", "construtor", "avaliador"])
            curator = db.execute("SELECT requested_class,actual_provider FROM role_handoffs WHERE run_id=? AND role='curador'", (rid,)).fetchone()
            self.assertEqual(tuple(curator), ("capable", "deterministic_baseline"))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM model_usage").fetchone()[0], 0)
        production.review(rid, True, "Guia útil como simulação; demanda real não validada")
        with storage.connect() as db:
            self.assertEqual(db.execute("SELECT status FROM production_runs WHERE id=?", (rid,)).fetchone()[0], "completed_internal")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM production_decisions WHERE run_id=?", (rid,)).fetchone()[0], 1)
        with self.assertRaises(ValueError):
            production.review(rid, True, "duplicada")

    def test_api_auth_and_no_empty_run(self):
        client = TestClient(app)
        headers = {"x-auton-token": (storage.DATA / "token").read_text()}
        self.assertEqual(client.post("/api/production").status_code, 401)
        self.assertEqual(client.post("/api/production", headers=headers).status_code, 400)
        self.assertEqual(client.post("/api/demands", headers=headers, json={"title": "Teste", "details": "Descrição de teste com detalhes."}).status_code, 200)
        rid = client.post("/api/production", headers=headers).json()["id"]
        self.assertEqual(rid, 1)
        state = client.get("/api/state", headers=headers).json()
        self.assertEqual(len(state["production_items"]), 1)
        client.close()

    def test_manual_bridge_history_is_paused_and_preserved(self):
        with storage.connect() as db:
            db.execute("ALTER TABLE production_runs ADD COLUMN mode TEXT NOT NULL DEFAULT 'baseline'")
            db.execute("CREATE TABLE codex_requests(id INTEGER PRIMARY KEY, run_id INTEGER, prompt TEXT, status TEXT, response_json TEXT, created_at TEXT, completed_at TEXT)")
            db.execute("INSERT INTO production_runs(id,status,phase,mode,created_at,updated_at) VALUES(1,'waiting_codex','codex_wait','codex_manual',?,?)", (storage.now(), storage.now()))
            db.execute("INSERT INTO codex_requests(run_id,prompt,status,created_at) VALUES(1,'pedido antigo','prepared',?)", (storage.now(),))
        storage.init()
        with storage.connect() as db:
            status = db.execute("SELECT status FROM production_runs WHERE id=1").fetchone()[0]
        self.assertEqual(status, "paused_unsupported")
        exported = storage.export_json()
        self.assertEqual(exported["legacy_codex_requests"][0]["prompt"], "pedido antigo")


if __name__ == "__main__":
    unittest.main()
