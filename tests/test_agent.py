import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from auton import agent, storage
from auton.api import app


class AgentConversationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=storage.ROOT)
        storage.DATA = Path(self.tmp.name)
        storage.init()
        self.client = TestClient(app)
        self.headers = {"x-auton-token": (storage.DATA / "token").read_text()}

    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()

    def post(self, path, payload=None):
        return self.client.post(path, headers=self.headers, json=payload or {})

    def test_goal_link_proposal_approval_resume_and_history(self):
        goal = self.post("/api/goals", {"title": "Treinar curadoria de demanda"}).json()["id"]
        cid = self.post("/api/agent/conversations", {"goal_id": goal}).json()["id"]
        sent = self.post(f"/api/agent/conversations/{cid}/messages", {
            "content": "Organize esta demanda fictícia e prepare um guia interno", "complexity": "high"})
        self.assertEqual(sent.status_code, 200)
        tid = sent.json()["turn_id"]
        state = self.client.get("/api/state", headers=self.headers).json()
        turn = state["agent_turns"][0]
        self.assertEqual(state["agent_conversations"][0]["goal_id"], goal)
        self.assertEqual((turn["requested_route"], turn["actual_provider"], turn["status"]),
                         ("chatgpt_plus", "fake_capable", "waiting_approval"))
        self.assertGreater(turn["estimated_input_tokens"], 0)
        self.assertIsNone(turn["result"])
        self.assertEqual(self.post(f"/api/agent/conversations/{cid}/messages", {"content": "Outra"}).status_code, 400)
        self.assertEqual(self.post(f"/api/agent/turns/{tid}/approve", {"feedback": "Apenas treino"}).json()["status"], "approved")
        self.assertTrue(agent.tick())
        self.assertFalse(agent.tick())
        completed = self.client.get("/api/state", headers=self.headers).json()["agent_turns"][0]
        self.assertEqual(completed["status"], "completed")
        self.assertIn("Nenhum modelo ChatGPT foi chamado", completed["result"])
        self.assertEqual(completed["feedback"], "Apenas treino")
        self.assertEqual(self.post(f"/api/agent/turns/{tid}/approve").status_code, 400)
        self.assertIn("agent_turns", storage.export_json())

    def test_rules_reject_cancel_and_live_blocked(self):
        cid = self.post("/api/agent/conversations").json()["id"]
        path = f"/api/agent/conversations/{cid}/messages"
        self.assertEqual(self.client.post(path, json={"content": "sem token"}).status_code, 401)
        self.assertEqual(self.post(path, {"content": "Usar ChatGPT", "mode": "live"}).status_code, 400)
        self.assertEqual(self.post(path, {"content": "Ação externa", "risk": "high"}).status_code, 400)
        self.assertEqual(self.client.get("/api/state", headers=self.headers).json()["agent_turns"], [])
        tid = self.post(path, {"content": "Organizar ideia simples"}).json()["turn_id"]
        with storage.connect() as db:
            row = db.execute("SELECT requested_route,actual_provider FROM agent_turns WHERE id=?", (tid,)).fetchone()
            self.assertEqual(tuple(row), ("rules", "rules"))
        self.assertEqual(self.post(f"/api/agent/turns/{tid}/reject").json()["status"], "rejected")
        self.assertFalse(agent.tick())
        another = self.post(path, {"content": "Outra ideia"}).json()["turn_id"]
        self.assertEqual(self.post(f"/api/agent/turns/{another}/cancel").json()["status"], "cancelled")
        self.assertFalse(agent.tick())
        self.assertEqual(self.client.get("/api/agent/status", headers=self.headers).json()["live_available"], False)

    def test_recover_approved_fake_turn_after_interruption(self):
        cid = agent.create_conversation()
        tid = agent.send(cid, "Desenhar roteiro fictício", "medium")
        agent.decide(tid, "approve")
        with storage.connect() as db:
            db.execute("UPDATE agent_turns SET status='running' WHERE id=?", (tid,))
        agent.recover()
        self.assertTrue(agent.tick())
        with storage.connect() as db:
            self.assertEqual(db.execute("SELECT status FROM agent_turns WHERE id=?", (tid,)).fetchone()[0], "completed")


if __name__ == "__main__":
    unittest.main()
