import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("AUTON_DATA_DIR", ROOT / ".auton"))


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect():
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATA / "auton.db", timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA journal_mode=WAL")
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init():
    DATA.mkdir(parents=True, exist_ok=True)
    token = DATA / "token"
    if not token.exists():
        token.write_text(secrets.token_urlsafe(32), encoding="utf-8")
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS schema_version(version INTEGER PRIMARY KEY);
        INSERT OR IGNORE INTO schema_version VALUES(1);
        INSERT OR IGNORE INTO schema_version VALUES(2);
        INSERT OR IGNORE INTO schema_version VALUES(3);
        INSERT OR IGNORE INTO schema_version VALUES(4);
        CREATE TABLE IF NOT EXISTS goals(
          id INTEGER PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL,
          phase TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
          cancelled INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS opportunities(
          id INTEGER PRIMARY KEY, goal_id INTEGER NOT NULL REFERENCES goals(id),
          title TEXT NOT NULL, description TEXT NOT NULL, source TEXT NOT NULL,
          simulated INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS tasks(
          id INTEGER PRIMARY KEY, goal_id INTEGER NOT NULL REFERENCES goals(id),
          title TEXT NOT NULL, status TEXT NOT NULL, tool TEXT, result TEXT
        );
        CREATE TABLE IF NOT EXISTS events(
          id INTEGER PRIMARY KEY, goal_id INTEGER REFERENCES goals(id),
          kind TEXT NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS approvals(
          id INTEGER PRIMARY KEY, goal_id INTEGER NOT NULL REFERENCES goals(id),
          action TEXT NOT NULL, detail TEXT NOT NULL, status TEXT NOT NULL,
          decided_at TEXT
        );
        CREATE TABLE IF NOT EXISTS memories(
          id INTEGER PRIMARY KEY, goal_id INTEGER NOT NULL REFERENCES goals(id),
          content TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS skills(
          id INTEGER PRIMARY KEY, goal_id INTEGER NOT NULL REFERENCES goals(id),
          name TEXT NOT NULL, version TEXT NOT NULL, status TEXT NOT NULL,
          procedure TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS model_usage(
          id INTEGER PRIMARY KEY, goal_id INTEGER REFERENCES goals(id),
          provider TEXT NOT NULL, model TEXT NOT NULL,
          input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL,
          cost_usd REAL NOT NULL, latency_ms INTEGER NOT NULL DEFAULT 0,
          outcome TEXT NOT NULL DEFAULT 'ok', rationale TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages(
          id INTEGER PRIMARY KEY, role TEXT NOT NULL, content TEXT NOT NULL,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS exercise_evaluations(
          id INTEGER PRIMARY KEY, case_id TEXT NOT NULL, response TEXT NOT NULL,
          passed INTEGER NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS projects(
          id INTEGER PRIMARY KEY, goal_id INTEGER NOT NULL UNIQUE REFERENCES goals(id),
          name TEXT NOT NULL, status TEXT NOT NULL, simulated INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS deliverables(
          id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id),
          kind TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS feedback(
          id INTEGER PRIMARY KEY, goal_id INTEGER NOT NULL REFERENCES goals(id),
          approved INTEGER NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS skill_versions(
          id INTEGER PRIMARY KEY, skill_id INTEGER NOT NULL REFERENCES skills(id),
          version TEXT NOT NULL, source_goal_id INTEGER NOT NULL REFERENCES goals(id),
          preconditions TEXT NOT NULL, acceptance TEXT NOT NULL,
          procedure TEXT NOT NULL, created_at TEXT NOT NULL,
          UNIQUE(skill_id,version)
        );
        CREATE TABLE IF NOT EXISTS skill_runs(
          id INTEGER PRIMARY KEY, skill_version_id INTEGER NOT NULL REFERENCES skill_versions(id),
          case_title TEXT NOT NULL, output TEXT NOT NULL,
          passed INTEGER NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL
        );
        INSERT OR IGNORE INTO skill_versions(skill_id,version,source_goal_id,preconditions,acceptance,procedure,created_at)
          SELECT s.id,s.version,s.goal_id,
          'Caso fictício; sem dados pessoais ou contato externo',
          'Marcar simulação; indicar incerteza; pedir revisão humana',
          s.procedure,datetime('now') FROM skills s;
        """)


def rows(db, sql, args=()):
    return [dict(r) for r in db.execute(sql, args).fetchall()]


def event(db, goal_id, kind, detail):
    db.execute("INSERT INTO events(goal_id,kind,detail,created_at) VALUES(?,?,?,?)",
               (goal_id, kind, detail, now()))


def export_json():
    with connect() as db:
        names = ("goals", "opportunities", "tasks", "events", "approvals", "memories", "skills", "model_usage", "messages", "exercise_evaluations", "projects", "deliverables", "feedback", "skill_versions", "skill_runs")
        return {name: rows(db, f"SELECT * FROM {name}") for name in names}
