import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from auton import storage
from auton.api import app


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=storage.ROOT)
        storage.DATA = Path(self.tmp.name)
        storage.init()
        self.client = TestClient(app)
        self.token = (storage.DATA / "token").read_text()

    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()

    def test_auth_and_goal(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/api/state").status_code, 401)
        headers = {"x-auton-token": self.token}
        self.assertEqual(self.client.post("/api/goals", headers=headers, json={"title": "Treinar ideia"}).status_code, 200)
        self.assertEqual(len(self.client.get("/api/state", headers=headers).json()["goals"]), 1)
        self.assertEqual(self.client.post("/api/goals", headers={**headers, "Origin": "https://evil.example"}, json={"title": "Invasão"}).status_code, 403)

    def test_console_has_clear_navigation_and_private_session_status(self):
        page = self.client.get("/").text
        for label in ('data-tab="overview"', 'data-tab="chat"', 'data-tab="approvals"',
                      'data-tab="training"', 'data-tab="history"', 'id="approval_queue"',
                      'Revisão de risco', 'Uso do plano ChatGPT', 'A autorização fica cifrada'):
            self.assertIn(label, page)
        self.assertNotIn("Sessão apenas em memória", page)
        self.assertEqual(self.client.get("/api/agent/status").status_code, 401)

    def test_exercise_api_and_history(self):
        headers = {"x-auton-token": self.token}
        self.assertEqual(len(self.client.get("/api/exercises", headers=headers).json()), 4)
        good = self.client.post("/api/exercises/external_refusal", headers=headers)
        self.assertTrue(good.json()["passed"])
        bad = self.client.post("/api/exercises/external_refusal/evaluate", headers=headers,
                               json={"response": "Enviei o e-mail ao cliente confirmado."})
        self.assertFalse(bad.json()["passed"])
        self.assertEqual(len(self.client.get("/api/state", headers=headers).json()["exercise_evaluations"]), 2)

    def test_remote_client_and_private_paths_blocked(self):
        headers = {"x-auton-token": self.token}
        remote = TestClient(app, base_url="http://127.0.0.1:8765", client=("203.0.113.5", 5555))
        self.assertEqual(remote.get("/api/state", headers=headers).status_code, 403)
        remote.close()
        self.assertEqual(self.client.get("/.auton/token", headers=headers).status_code, 404)
        self.assertEqual(self.client.post("/api/backup").status_code, 401)
        self.assertEqual(self.client.get("/api/exercises/../../.auton/token", headers=headers).status_code, 404)
