import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import jwt
import httpx
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from auton import agent, secure_store, siwc, storage
from auton.api import app


class FakeResponse:
    def __init__(self, data=None, lines=None, status=200):
        self.data, self.lines, self.status = data or {}, lines or [], status

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status >= 400:
            raise httpx.HTTPStatusError("Erro de teste", request=httpx.Request("POST", siwc.TOKEN_URL),
                                        response=httpx.Response(self.status, json=self.data))

    def iter_lines(self):
        return iter(self.lines)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class FakeHttp:
    def __init__(self, token, jwk):
        self.token, self.jwk = token, jwk
        self.requests = []
        self.stream_lines = []
        self.refresh_count = 0
        self.refresh_error = None

    def get(self, url, **kwargs):
        self.requests.append(("GET", url, kwargs))
        if url == siwc.DISCOVERY_URL:
            return FakeResponse({"issuer": "https://auth.openai.com", "jwks_uri": "https://auth.openai.com/keys",
                                 "revocation_endpoint": "https://auth.openai.com/api/accounts/oauth/revoke"})
        if url.endswith("/keys"):
            return FakeResponse({"keys": [self.jwk]})
        if url.endswith("/models"):
            return FakeResponse({"models": [{"slug": "test-model", "display_name": "Teste", "visibility": "list"}]})
        raise AssertionError(url)

    def post(self, url, **kwargs):
        self.requests.append(("POST", url, kwargs))
        if url.endswith("/revoke"):
            return FakeResponse()
        if kwargs.get("data", {}).get("grant_type") == "refresh_token":
            self.refresh_count += 1
            if self.refresh_error:
                return FakeResponse({"error": self.refresh_error}, status=400 if self.refresh_error == "invalid_grant" else 503)
            return FakeResponse({"access_token": f"rotated-access-{self.refresh_count}",
                                 "refresh_token": f"rotated-refresh-{self.refresh_count}",
                                 "token_type": "Bearer", "expires_in": 600,
                                 "refresh_token_expires_in": 3600})
        return FakeResponse({"id_token": self.token, "access_token": "fake-access-secret", "token_type": "Bearer",
                             "refresh_token": "fake-refresh-secret", "scope": "openid offline_access resource.invoke chatgpt.tokens.use.direct",
                             "expires_in": 600, "refresh_token_expires_in": 3600})

    def stream(self, method, url, **kwargs):
        self.requests.append((method, url, kwargs))
        return FakeResponse(lines=self.stream_lines)


class SiwcTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=storage.ROOT)
        storage.DATA = Path(self.tmp.name)
        storage.init()
        siwc.disconnect(http=FakeHttp("", {}))
        siwc.restore()
        self.client = TestClient(app)
        self.headers = {"x-auton-token": (storage.DATA / "token").read_text()}

    def tearDown(self):
        siwc.disconnect(http=FakeHttp("", {}))
        self.client.close()
        self.tmp.cleanup()

    def authorize_fake(self):
        url = siwc.start()
        params = parse_qs(urlparse(url).query)
        pending = siwc._pending
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        key = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key()))
        key["kid"] = "test-key"
        token = jwt.encode({"iss": "https://auth.openai.com", "aud": "oaiapp_test", "sub": "owner-test",
                            "exp": int(time.time()) + 600, "nonce": pending.nonce}, private,
                           algorithm="RS256", headers={"kid": "test-key"})
        http = FakeHttp(token, key)
        siwc.finish(params["state"][0], "fake-code", "oaiapp_test", http=http)
        return http, params

    def test_start_requires_api_token_and_invalid_callback_cannot_exchange(self):
        self.assertEqual(self.client.post("/api/siwc/start").status_code, 401)
        self.assertEqual(self.client.get("/auth/callback?state=wrong&code=fake&client_id=oaiapp_bad").status_code, 400)
        url = self.client.post("/api/siwc/start", headers=self.headers).json()["authorization_url"]
        params = parse_qs(urlparse(url).query)
        self.assertEqual(urlparse(url).hostname, "auth.openai.com")
        self.assertEqual(params["client_id"], ["dynamic_agent_client"])
        self.assertEqual(params["redirect_uri"], [siwc.CALLBACK])
        self.assertIn("chatgpt.tokens.use.direct", params["scope"][0])
        self.assertTrue((storage.DATA / "siwc_host_id").exists())
        self.assertEqual(self.client.get("/auth/callback?state=wrong&code=fake&client_id=oaiapp_bad").status_code, 400)
        self.assertFalse(siwc.status()["live_available"])
        self.assertTrue(siwc.status()["authentication_started"])

    def test_verified_session_catalog_inference_and_encrypted_store(self):
        http, params = self.authorize_fake()
        self.assertTrue(siwc.status()["live_available"])
        self.assertEqual((storage.DATA / "siwc_client_id").read_text(), "oaiapp_test")
        self.assertFalse(any("fake-access-secret" in p.read_text(errors="ignore") or "fake-refresh-secret" in p.read_text(errors="ignore")
                             for p in storage.DATA.iterdir() if p.is_file()))
        self.assertEqual(siwc.models(http=http)[0]["slug"], "test-model")
        self.assertTrue(siwc.model_allowed("test-model"))
        http.stream_lines = [
            'data: {"type":"response.output_text.delta","delta":"Plano interno."}',
            'data: {"type":"response.completed","response":{"usage":{"input_tokens":12,"output_tokens":3}}}',
        ]
        result, inp, out, latency = siwc.infer("Pedido", "test-model", http=http)
        self.assertEqual((result, inp, out), ("Plano interno.", 12, 3))
        self.assertGreaterEqual(latency, 0)
        sent = http.requests[-1][2]
        self.assertEqual(sent["json"]["store"], False)
        self.assertEqual(sent["json"]["stream"], True)
        self.assertNotIn("tools", sent["json"])
        self.assertEqual(siwc.status()["credentials_persisted"], True)
        http.stream_lines = ['data: {"type":"response.output_text.delta","delta":"Parcial"}']
        with self.assertRaises(ValueError):
            siwc.infer("Pedido", "test-model", http=http)
        http.stream_lines = ['data: {"type":"response.completed","response":{}}']
        with self.assertRaises(ValueError):
            siwc.infer("Pedido", "test-model", http=http)

    def test_returning_account_identity_cannot_change(self):
        self.authorize_fake()
        url = siwc.start()
        pending = siwc._pending
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        key = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key()))
        key["kid"] = "other-key"
        token = jwt.encode({"iss": "https://auth.openai.com", "aud": "oaiapp_test", "sub": "other-account",
                            "exp": int(time.time()) + 600, "nonce": pending.nonce}, private,
                           algorithm="RS256", headers={"kid": "other-key"})
        with self.assertRaises(ValueError):
            siwc.finish(parse_qs(urlparse(url).query)["state"][0], "fake-code", http=FakeHttp(token, key))
        self.assertEqual((storage.DATA / "siwc_subject").read_text(), "owner-test")

    def test_restore_refresh_rotation_and_disconnect(self):
        http, _ = self.authorize_fake()
        self.assertTrue(secure_store.exists())
        siwc._session = None  # Simula processo novo, sem ler token em texto.
        siwc.restore()
        self.assertTrue(siwc.status(http=http)["live_available"])
        siwc._session.expires_at = time.time() - 1
        self.assertTrue(siwc.status(http=http)["live_available"])
        self.assertEqual(http.refresh_count, 1)
        self.assertEqual(secure_store.load()["refresh_token"], "rotated-refresh-1")
        self.assertNotIn(b"rotated-refresh-1", (storage.DATA / secure_store.NAME).read_bytes())
        self.assertTrue(siwc.status(http=http)["live_available"])
        self.assertEqual(http.refresh_count, 1)
        result = siwc.disconnect(http=http)
        self.assertTrue(result["remote_revocation"])
        self.assertFalse(secure_store.exists())
        self.assertFalse(siwc.status(http=http)["live_available"])
        self.assertEqual(http.requests[-1][2]["data"]["token"], "rotated-refresh-1")

    def test_corrupt_and_expired_store_fail_closed(self):
        http, _ = self.authorize_fake()
        (storage.DATA / secure_store.NAME).write_bytes(b"invalid ciphertext")
        siwc.restore()
        self.assertFalse(siwc.status(http=http)["live_available"])
        self.assertIn("indisponível", siwc.status(http=http)["session_issue"])
        self.assertFalse(any(x[0] == "POST" for x in http.requests if x[2].get("data", {}).get("grant_type") == "refresh_token"))
        record = {"version": 1, "access_token": "x", "refresh_token": "y", "id_token": "z",
                  "client_id": "oaiapp_test", "subject": "owner-test", "expires_at": time.time()-1,
                  "refresh_expires_at": time.time()-1, "earliest_refresh_at": 0}
        secure_store.save(record)
        siwc.restore()
        self.assertFalse(siwc.status(http=http)["live_available"])
        self.assertIn("expirada", siwc.status(http=http)["session_issue"])

    def test_transient_refresh_preserves_store_terminal_error_clears_it(self):
        http, _ = self.authorize_fake()
        siwc._session.expires_at = time.time() - 1
        http.refresh_error = "temporarily_unavailable"
        self.assertFalse(siwc.status(http=http)["live_available"])
        self.assertTrue(secure_store.exists())
        self.assertIn("temporariamente", siwc.status(http=http)["session_issue"])
        self.assertEqual(http.refresh_count, 1)  # Backoff impede polling a cada atualização.
        siwc._retry_after = 0
        http.refresh_error = "invalid_grant"
        self.assertFalse(siwc.status(http=http)["live_available"])
        self.assertFalse(secure_store.exists())
        self.assertIn("revogada", siwc.status(http=http)["session_issue"])

    def test_live_turn_needs_approval_and_cancellation_discards_result(self):
        http, _ = self.authorize_fake()
        siwc.models(http=http)
        cid = agent.create_conversation()
        tid = agent.send(cid, "Curadoria de demanda fictícia", "high", mode="live", model="test-model")
        with storage.connect() as db:
            row = db.execute("SELECT status,actual_provider FROM agent_turns WHERE id=?", (tid,)).fetchone()
        self.assertEqual(tuple(row), ("waiting_approval", "siwc_responses"))
        self.assertFalse(agent.tick())
        agent.decide(tid, "approve")
        with patch.object(siwc, "infer", return_value=("Guia validado apenas como texto", 10, 5, 42)):
            self.assertTrue(agent.tick())
        with storage.connect() as db:
            row = db.execute("SELECT status,input_tokens,output_tokens,latency_ms FROM agent_turns WHERE id=?", (tid,)).fetchone()
        self.assertEqual(tuple(row), ("completed", 10, 5, 42))
        other = agent.send(cid, "Outra demanda fictícia", "medium", mode="live", model="test-model")
        agent.decide(other, "approve")
        def cancelled_infer(*args):
            agent.decide(other, "cancel")
            return "Resposta tardia", 9, 9, 9
        with patch.object(siwc, "infer", side_effect=cancelled_infer):
            agent.tick()
        with storage.connect() as db:
            row = db.execute("SELECT status,result FROM agent_turns WHERE id=?", (other,)).fetchone()
        self.assertEqual(tuple(row), ("cancelled", None))


if __name__ == "__main__":
    unittest.main()
