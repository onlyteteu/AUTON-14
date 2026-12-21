"""Cópias consistentes do SQLite; nenhum segredo é incluído."""
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from . import storage


def verify(path):
    with closing(sqlite3.connect(f"file:{Path(path).resolve().as_posix()}?mode=ro", uri=True)) as db:
        return db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def create_backup():
    storage.ensure_data_dir()
    directory = storage.DATA / "backups"
    if not directory.resolve().is_relative_to(storage.DATA.resolve()):
        raise ValueError("Backups devem ficar dentro de .auton")
    directory.mkdir(parents=True, exist_ok=True)
    name = f"auton-{storage.now().replace(':', '').replace('+', '_')}-{secrets.token_hex(3)}.db"
    target = directory / name
    with storage.connect() as source, closing(sqlite3.connect(target)) as destination:
        source.backup(destination)
    if not verify(target):
        target.unlink(missing_ok=True)
        raise RuntimeError("Backup não passou na verificação de integridade")
    return target


def restore_to(source, target):
    """Restaura somente para arquivo novo; nunca substitui banco ativo."""
    storage.ensure_data_dir()
    source, target = Path(source).resolve(), Path(target).resolve()
    if not (storage.DATA / "backups").resolve().is_relative_to(storage.DATA.resolve()):
        raise ValueError("Backups devem ficar dentro de .auton")
    if not source.is_relative_to((storage.DATA / "backups").resolve()):
        raise ValueError("Backup de origem deve estar dentro de .auton/backups")
    if not target.is_relative_to(storage.DATA.resolve()):
        raise ValueError("Destino deve ficar dentro de .auton")
    if target.exists() or target == (storage.DATA / "auton.db").resolve():
        raise ValueError("Destino deve ser um arquivo novo fora do banco ativo")
    if not verify(source):
        raise ValueError("Backup inválido")
    target.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(source)) as original, closing(sqlite3.connect(target)) as restored:
        original.backup(restored)
    return verify(target)
