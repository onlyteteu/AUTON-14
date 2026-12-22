import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from auton import engine, models, policy, storage


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=storage.ROOT)
        storage.DATA = Path(self.tmp.name)
        storage.init()

    def tearDown(self):
        self.tmp.cleanup()

    def test_simulated_flow_and_review(self):
        from auton import training_policy
        training_policy.set_enabled(False)
        gid = engine.create_goal("Treinar avaliação de hipótese de serviço")
        for _ in range(8):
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

    def test_safe_training_auto_without_skill_and_manual_switch(self):
        from auton import training_policy
        gid = engine.create_goal('Treino fictício seguro')
        for _ in range(8):
            engine.tick(gid)
        with storage.connect() as db:
            self.assertEqual(db.execute('SELECT status FROM goals WHERE id=?', (gid,)).fetchone()[0], 'completed_auto')
            self.assertEqual(db.execute('SELECT COUNT(*) FROM skills WHERE goal_id=?', (gid,)).fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM approvals WHERE goal_id=?', (gid,)).fetchone()[0], 0)
        training_policy.set_enabled(False)
        with storage.connect() as db:
            self.assertFalse(training_policy.enabled(db))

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

    def test_explicit_route_and_cancel_during_model(self):
        gid = engine.create_goal("Curto", complexity="medium", local_token_budget=64)
        for _ in range(4):
            engine.tick(gid)
        with storage.connect() as db:
            summary = db.execute("SELECT context_summary,complexity FROM goal_policies WHERE goal_id=?", (gid,)).fetchone()
            self.assertIn("ficha simulada", summary["context_summary"])
            self.assertLessEqual(len(summary["context_summary"]), 200)
            self.assertEqual(summary["complexity"], "medium")
        def delayed(*args, **kwargs):
            self.assertEqual(kwargs["difficulty"], "medium")
            engine.cancel(gid)
            return models.fallback("Curto"), [models.usage("deterministic", "template", 0, 0, 0, "ok", "test")]
        with patch("auton.engine.models.draft", side_effect=delayed):
            self.assertFalse(engine.tick(gid))
        with storage.connect() as db:
            self.assertEqual(db.execute("SELECT status FROM goals WHERE id=?", (gid,)).fetchone()[0], "cancelled")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM model_usage WHERE goal_id=?", (gid,)).fetchone()[0], 0)

    def test_high_risk_stops_before_model_or_delivery(self):
        gid = engine.create_goal("Treinar revisão sensível", complexity="high", risk="high")
        for _ in range(4):
            engine.tick(gid)
        with storage.connect() as db:
            self.assertEqual(db.execute("SELECT status FROM goals WHERE id=?", (gid,)).fetchone()[0], "waiting_approval")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM model_usage WHERE goal_id=?", (gid,)).fetchone()[0], 0)
            approval = db.execute("SELECT id FROM approvals WHERE goal_id=?", (gid,)).fetchone()[0]
        engine.decide(approval, True)
        with storage.connect() as db:
            self.assertEqual(db.execute("SELECT status FROM goals WHERE id=?", (gid,)).fetchone()[0], "blocked")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM skills WHERE goal_id=?", (gid,)).fetchone()[0], 0)

    def test_unknown_token_count_persists_after_fallback(self):
        gid = engine.create_goal("Treinar política explícita", complexity="medium")
        for _ in range(4):
            engine.tick(gid)
        attempts = [models.usage("ollama", "local", 0, 0, 100000, "timeout", "test"),
                    models.usage("deterministic", "template", 0, 0, 0, "fallback", "test")]
        with patch("auton.engine.models.draft", return_value=(models.fallback("Teste"), attempts)):
            engine.tick(gid)
        with storage.connect() as db:
            got = db.execute("SELECT provider,token_counts_known FROM model_usage WHERE goal_id=? ORDER BY id", (gid,)).fetchall()
            self.assertEqual([(r["provider"], r["token_counts_known"]) for r in got],
                             [("ollama", 0), ("deterministic", 1)])

    def test_role_selected_from_task_type(self):
        first = engine.create_goal("Revisar hipótese fictícia", task_type="quality_review")
        second = engine.create_goal("Preparar hipótese fictícia", task_type="hypothesis_brief")
        with storage.connect() as db:
            roles = [db.execute("SELECT selected_role FROM goal_policies WHERE goal_id=?", (gid,)).fetchone()[0]
                     for gid in (first, second)]
        self.assertEqual(roles, ["avaliador", "executor"])


if __name__ == "__main__":
    unittest.main()
