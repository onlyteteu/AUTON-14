import tempfile
import unittest
from pathlib import Path

from auton import engine, models, policy, storage


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        storage.DATA = Path(self.tmp.name)
        storage.init()

    def tearDown(self):
        self.tmp.cleanup()

    def test_simulated_flow_and_review(self):
        gid = engine.create_goal("Treinar avaliação de hipótese de serviço")
        for _ in range(7):
            self.assertTrue(engine.tick(gid))
        self.assertFalse(engine.tick(gid))
        with storage.connect() as db:
            goal = db.execute("SELECT * FROM goals WHERE id=?", (gid,)).fetchone()
            self.assertEqual(goal["status"], "waiting_approval")
            opp = db.execute("SELECT * FROM opportunities WHERE goal_id=?", (gid,)).fetchone()
            self.assertEqual(opp["simulated"], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM projects WHERE goal_id=?", (gid,)).fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM deliverables").fetchone()[0], 1)
            approval = db.execute("SELECT id FROM approvals WHERE goal_id=?", (gid,)).fetchone()[0]
        engine.decide(approval, True, "Clareza adequada; confirmar demanda antes de qualquer oferta.")
        with storage.connect() as db:
            self.assertEqual(db.execute("SELECT status FROM goals WHERE id=?", (gid,)).fetchone()[0], "completed")
            self.assertEqual(db.execute("SELECT status FROM skills WHERE goal_id=?", (gid,)).fetchone()[0], "candidate")
            self.assertEqual(db.execute("SELECT cost_usd FROM model_usage WHERE goal_id=?", (gid,)).fetchone()[0], 0)
            self.assertIn("confirmar demanda", db.execute("SELECT note FROM feedback WHERE goal_id=?", (gid,)).fetchone()[0])
            self.assertEqual(db.execute("SELECT status FROM projects WHERE goal_id=?", (gid,)).fetchone()[0], "reviewed")

    def test_cancel_and_restart(self):
        gid = engine.create_goal("Treinar retomada")
        engine.tick(gid)
        # Nova chamada usa o estado persistido; não recria a primeira etapa.
        engine.tick(gid)
        engine.cancel(gid)
        self.assertFalse(engine.tick(gid))
        with storage.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM opportunities WHERE goal_id=?", (gid,)).fetchone()[0], 1)

    def test_policy_and_router(self):
        with self.assertRaises(policy.PolicyDenied):
            policy.require_tool("send_email")
        self.assertEqual(models.route("low", "low", 64, 0, "qwen")[0], "deterministic")
        self.assertEqual(models.route("medium", "low", 64, 0, "qwen")[0], "ollama")
        self.assertEqual(models.route("medium", "low", 64, 1, "qwen")[0], "deterministic")
        self.assertEqual(models.route("medium", "high", 64, 0, "qwen")[0], "blocked")
        self.assertEqual(models.route("medium", "low", 0, 0, "qwen")[0], "deterministic")

    def test_local_failure_cooldown_expires(self):
        with storage.connect() as db:
            db.execute("INSERT INTO model_usage(provider,model,input_tokens,output_tokens,cost_usd,latency_ms,outcome,rationale,created_at) VALUES('ollama','local',0,0,0,8000,'timeout','test',?)", (storage.now(),))
            self.assertEqual(engine.local_failure_cooldown(db), 1)
            for _ in range(3):
                db.execute("INSERT INTO model_usage(provider,model,input_tokens,output_tokens,cost_usd,latency_ms,outcome,rationale,created_at) VALUES('deterministic','template',0,0,0,0,'ok','test',?)", (storage.now(),))
            self.assertEqual(engine.local_failure_cooldown(db), 0)


if __name__ == "__main__":
    unittest.main()
