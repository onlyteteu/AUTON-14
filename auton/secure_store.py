"""Credenciais OAuth cifradas por DPAPI para o usuário atual do Windows."""
import json
import os
import secrets

import win32crypt

from . import storage

NAME = "siwc_session.dpapi"
ENTROPY = b"Auton14-SIWC-v1"
NO_UI = 1  # CRYPTPROTECT_UI_FORBIDDEN; escopo padrão da DPAPI é o usuário atual.


def _path():
    storage.ensure_data_dir()
    path = storage.DATA / NAME
    if not path.resolve().is_relative_to(storage.DATA.resolve()):
        raise ValueError("Caminho de sessão fora de .auton")
    return path


def exists():
    return _path().exists()


def save(record):
    """Grava apenas ciphertext; substitui a credencial rotativa atomicamente."""
    payload = json.dumps(record, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    sealed = win32crypt.CryptProtectData(payload, "Auton 14 ChatGPT", ENTROPY, None, None, NO_UI)
    target = _path()
    temp = storage.DATA / ("siwc_session." + secrets.token_hex(8) + ".tmp")
    if not temp.resolve().is_relative_to(storage.DATA.resolve()):
        raise ValueError("Caminho temporário fora de .auton")
    try:
        with temp.open("xb") as file:
            file.write(sealed)
            file.flush()
            os.fsync(file.fileno())
        # Revalida o destino para impedir redirecionamento por link criado após _path().
        _path()
        os.replace(temp, target)
    finally:
        if temp.exists():
            temp.unlink()


def load():
    path = _path()
    if not path.exists():
        return None
    ciphertext = path.read_bytes()
    if len(ciphertext) > 65536:
        raise ValueError("Arquivo de sessão inválido")
    plaintext = win32crypt.CryptUnprotectData(ciphertext, ENTROPY, None, None, NO_UI)[1]
    record = json.loads(plaintext.decode("utf-8"))
    if not isinstance(record, dict) or record.get("version") != 1:
        raise ValueError("Formato de sessão inválido")
    return record


def delete():
    _path().unlink(missing_ok=True)
