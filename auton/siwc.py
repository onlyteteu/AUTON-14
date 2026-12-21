"""Sign in with ChatGPT para projeto pessoal local; nenhuma sessão é lida implicitamente."""
import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
import uuid
from dataclasses import dataclass, field
from urllib.parse import urlencode

import httpx
import jwt

from . import storage

AUTH_URL = "https://auth.openai.com/api/accounts/authorize"
TOKEN_URL = "https://auth.openai.com/api/accounts/oauth/token"
DISCOVERY_URL = "https://auth.openai.com/.well-known/openid-configuration"
RESOURCE = "https://api.openai.com/v1"
SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
CALLBACK = "http://127.0.0.1:8765/auth/callback"
LOCK = threading.RLock()


@dataclass
class Pending:
    state: str
    nonce: str
    verifier: str
    client_id: str
    created: float


@dataclass
class Session:
    access_token: str
    client_id: str
    expires_at: float
    models: list[dict] = field(default_factory=list)


_pending: Pending | None = None
_session: Session | None = None


def _project_file(name):
    storage.ensure_data_dir()
    path = storage.DATA / name
    if not path.resolve().is_relative_to(storage.DATA.resolve()):
        raise ValueError("Caminho de autenticação fora de .auton")
    return path


def _identifier(name, factory):
    path = _project_file(name)
    if path.exists():
        return path.read_text(encoding="ascii").strip()
    value = factory()
    path.write_text(value, encoding="ascii")
    return value


def start():
    """Chamado somente pelo botão local autenticado; não faz requisição de rede."""
    global _pending
    host_id = _identifier("siwc_host_id", lambda: "urn:uuid:" + str(uuid.uuid4()))
    client_file = _project_file("siwc_client_id")
    client_id = client_file.read_text(encoding="ascii").strip() if client_file.exists() else "dynamic_agent_client"
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,200}", client_id):
        raise ValueError("Identificador de cliente local inválido")
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    pending = Pending(secrets.token_urlsafe(32), secrets.token_urlsafe(32), verifier, client_id, time.time())
    with LOCK:
        _pending = pending
    params = {"client_id": client_id, "ext_agent_host_id": host_id, "response_type": "code",
              "redirect_uri": CALLBACK, "scope": SCOPES, "resource": RESOURCE,
              "state": pending.state, "nonce": pending.nonce,
              "code_challenge_method": "S256", "code_challenge": challenge}
    if client_id == "dynamic_agent_client":
        params["agent_name_hint"] = "Auton 14"
    return AUTH_URL + "?" + urlencode(params)


def _validate_id_token(id_token, client_id, nonce, http):
    discovery = http.get(DISCOVERY_URL, timeout=10)
    discovery.raise_for_status()
    config = discovery.json()
    if config.get("issuer") != "https://auth.openai.com" or not str(config.get("jwks_uri", "")).startswith("https://auth.openai.com/"):
        raise ValueError("Metadados OIDC inesperados")
    keys = http.get(config["jwks_uri"], timeout=10)
    keys.raise_for_status()
    header = jwt.get_unverified_header(id_token)
    key = next((k for k in keys.json().get("keys", []) if k.get("kid") == header.get("kid")), None)
    if not key or header.get("alg") not in ("RS256", "ES256"):
        raise ValueError("Chave de assinatura não reconhecida")
    claims = jwt.decode(id_token, jwt.PyJWK.from_dict(key).key,
                        algorithms=[header["alg"]], audience=client_id,
                        issuer=config["issuer"], options={"require": ["exp", "iss", "aud", "sub", "nonce"]})
    if not hmac.compare_digest(str(claims["nonce"]), nonce):
        raise ValueError("Nonce inválido")
    return claims


def finish(state, code=None, client_id=None, error=None, http=httpx):
    """Callback OAuth: falha fechada; tokens ficam somente na memória do processo."""
    global _pending, _session
    with LOCK:
        pending = _pending
        if not pending or time.time() - pending.created > 300 or not hmac.compare_digest(state or "", pending.state):
            raise ValueError("Autorização expirada ou estado inválido")
        _pending = None
    if error:
        raise ValueError("Autorização não concedida")
    if not code:
        raise ValueError("Código de autorização ausente")
    issued = client_id if pending.client_id == "dynamic_agent_client" else pending.client_id
    if not issued or issued == "dynamic_agent_client" or not re.fullmatch(r"[A-Za-z0-9_-]{3,200}", issued) or (client_id and pending.client_id != "dynamic_agent_client" and client_id != pending.client_id):
        raise ValueError("Registro de cliente inválido")
    response = http.post(TOKEN_URL, data={"grant_type": "authorization_code", "client_id": issued,
                                          "code": code, "code_verifier": pending.verifier,
                                          "redirect_uri": CALLBACK, "resource": RESOURCE}, timeout=15)
    response.raise_for_status()
    data = response.json()
    if not {"chatgpt.tokens.use.direct", "resource.invoke"}.issubset(set(data.get("scope", "").split())):
        raise ValueError("Permissão para uso do plano não concedida")
    claims = _validate_id_token(data["id_token"], issued, pending.nonce, http)
    subject_file = _project_file("siwc_subject")
    if pending.client_id != "dynamic_agent_client" and subject_file.exists() and subject_file.read_text(encoding="utf-8") != claims["sub"]:
        raise ValueError("Conta retornada difere da registrada")
    if not data.get("access_token") or data.get("token_type", "").lower() != "bearer":
        raise ValueError("Resposta OAuth incompleta")
    expires = time.time() + min(int(data.get("expires_in", 0)), 3600)
    if expires <= time.time() + 60:
        raise ValueError("Token com validade insuficiente")
    subject_file.write_text(claims["sub"], encoding="utf-8")
    _project_file("siwc_client_id").write_text(issued, encoding="ascii")
    with LOCK:
        _session = Session(data["access_token"], issued, expires)


def status():
    with LOCK:
        ready = bool(_session and _session.expires_at > time.time() + 60)
        return {"chatgpt": "connected" if ready else "disconnected",
                "live_available": ready, "authentication_started": bool(_pending),
                "credentials_persisted": False}


def disconnect():
    global _session, _pending
    with LOCK:
        _session = None
        _pending = None


def models(http=httpx):
    with LOCK:
        session = _session
    if not session or session.expires_at <= time.time() + 60:
        raise ValueError("ChatGPT desconectado ou sessão expirada")
    response = http.get(RESOURCE + "/models", headers={"Authorization": "Bearer " + session.access_token}, timeout=15)
    response.raise_for_status()
    catalog = [{"slug": m["slug"], "display_name": str(m.get("display_name") or m["slug"])[:100]}
               for m in response.json().get("models", []) if m.get("visibility") == "list"
               and isinstance(m.get("slug"), str) and 1 <= len(m["slug"]) <= 100][:50]
    with LOCK:
        if _session is session:
            session.models = catalog
    return catalog


def model_allowed(model):
    with LOCK:
        return bool(_session and _session.expires_at > time.time() + 60 and
                    model in {m["slug"] for m in _session.models})


def infer(prompt, model, http=httpx):
    with LOCK:
        session = _session
    if not session or session.expires_at <= time.time() + 60:
        raise ValueError("ChatGPT desconectado ou sessão expirada")
    if model not in {m["slug"] for m in session.models}:
        raise ValueError("Modelo fora do catálogo autorizado")
    payload = {"model": model,
               "instructions": "Produza somente plano e curadoria textual interna em até 300 palavras. Não alegue pesquisa ou ação externa. Marque incertezas. Não peça ferramentas.",
               "input": [{"role": "user", "content": prompt[:3000]}], "store": False, "stream": True}
    content = []
    completed = None
    started = time.monotonic()
    with http.stream("POST", RESOURCE + "/responses", headers={"Authorization": "Bearer " + session.access_token},
                     json=payload, timeout=httpx.Timeout(30.0, connect=10.0)) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if time.monotonic() - started > 120:
                raise TimeoutError("Prazo de inferência excedido")
            if not line.startswith("data:"):
                continue
            raw = line[5:].strip()
            if raw == "[DONE]":
                continue
            event = json.loads(raw)
            kind = event.get("type")
            if kind == "response.output_text.delta":
                content.append(event.get("delta", ""))
                if sum(map(len, content)) > 4000:
                    raise ValueError("Resposta excedeu limite de texto")
            elif kind in ("response.failed", "response.incomplete", "error"):
                raise ValueError("Inferência não concluída")
            elif kind == "response.completed":
                completed = event.get("response", {})
    if completed is None:
        raise ValueError("Fluxo terminou sem response.completed")
    result = "".join(content).strip()
    if not result:
        raise ValueError("Resposta concluída sem texto")
    usage = completed.get("usage") or {}
    return result, usage.get("input_tokens"), usage.get("output_tokens"), int((time.monotonic() - started) * 1000)
