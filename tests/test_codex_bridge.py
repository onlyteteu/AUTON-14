import json
import tempfile
import unittest
from pathlib import Path

from auton import codex_bridge, production, storage


class CodexBridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=storage.ROOT)
        storage.DATA = Path(self.tmp.name)
        storage.init()

    def tearDown(self):
        self.tmp.cleanup()

    def result(self, first, second, selected):
        return json.dumps({
            "analyses": [
                {"demand_id": first, "problem": "Retrabalho em processo manual", "evidence_gaps": ["volume real"], "feasibility": "Amostra interna viável"},
                {"demand_id": second, "problem": "Pedidos sem triagem consistente", "evidence_gaps": ["comprador real"], "feasibility": "Escopo pequeno é viável"}
            ],
            "selected_demand_id": selected,
            "selection_reason": "Escolhida para uma amostra interna de escopo limitado.",
            "guide_steps": ["Definir entradas e saídas", "Criar ficha de triagem interna", "Verificar amostra com casos fictícios"],
            "acceptance_checks": ["Entradas documentadas", "Amostra marcada como simulada"],
            "uncertainties": ["Demanda real não verificada"]
        })

    def test_manual_handoff_validates_all_demands_and_resumes(self):
        first = production.add_demand("Pedido A", "Retrabalho em processo manual simulado")
        second = production.add_demand("Pedido B", "Falta triagem em solicitações fictícias")
        rid = production.start("codex_manual")
        self.assertTrue(production.tick(rid))
        with storage.connect() as db:
            run = db.execute("SELECT status FROM production_runs WHERE id=?", (rid,)).fetchone()
            req = db.execute("SELECT prompt,status FROM codex_requests WHERE run_id=?", (rid,)).fetchone()
            self.assertEqual(run["status"], "waiting_codex")
            self.assertIn("Pedido A", req["prompt"])
            self.assertEqual(req["status"], "prepared")
        self.assertFalse(production.tick(rid))
        with self.assertRaises(ValueError):
            codex_bridge.accept(rid, self.result(first, second, 999))
        with storage.connect() as db:
            self.assertEqual(db.execute("SELECT status FROM codex_requests WHERE run_id=?", (rid,)).fetchone()[0], "prepared")
        codex_bridge.accept(rid, self.result(first, second, second))
        for _ in range(3):
            production.tick(rid)
        with storage.connect() as db:
            run = db.execute("SELECT status,selected_demand_id,guide,artifact FROM production_runs WHERE id=?", (rid,)).fetchone()
            self.assertEqual(run["status"], "waiting_review")
            self.assertEqual(run["selected_demand_id"], second)
            self.assertIn("Definir entradas", run["artifact"])
            provider = db.execute("SELECT actual_provider FROM role_handoffs WHERE run_id=? AND role='curador'", (rid,)).fetchone()[0]
            self.assertEqual(provider, "manual_import_unverified")


if __name__ == "__main__":
    unittest.main()
