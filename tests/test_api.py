import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from auton import storage
from auton.api import app


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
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
