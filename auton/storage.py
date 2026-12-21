import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / ".auton"


def ensure_data_dir():
    """Impede configuração ou link que redirecione dados para arquivos pessoais."""
    if not DATA.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("Diretório de dados deve ficar dentro do projeto")
    DATA.mkdir(parents=True, exist_ok=True)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect():
    ensure_data_dir()
    database = DATA / "auton.db"
    if not database.resolve().is_relative_to(DATA.resolve()):
        raise ValueError("Banco deve ficar dentro de .auton")
    db = sqlite3.connect(database, timeout=10)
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
    ensure_data_dir()
    token = DATA / "token"
    if not token.resolve().is_relative_to(DATA.resolve()):
        raise ValueError("Token deve ficar dentro de .auton")
    if not token.exists():
        token.write_text(secrets.token_urlsafe(32), encoding="utf-8")
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS schema_version(version INTEGER PRIMARY KEY);
        INSERT OR IGNORE INTO schema_version VALUES(1);
        INSERT OR IGNORE INTO schema_version VALUES(2);
        INSERT OR IGNORE INTO schema_version VALUES(3);
        INSERT OR IGNORE INTO schema_version VALUES(4);
        INSERT OR IGNORE INTO schema_version VALUES(5);
        INSERT OR IGNORE INTO schema_version VALUES(6);
        INSERT OR IGNORE INTO schema_version VALUES(8);
        INSERT OR IGNORE INTO schema_version VALUES(9);
        INSERT OR IGNORE INTO schema_version VALUES(10);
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
        CREATE TABLE IF NOT EXISTS goal_policies(
          goal_id INTEGER PRIMARY KEY REFERENCES goals(id),
          task_type TEXT NOT NULL, complexity TEXT NOT NULL, risk TEXT NOT NULL,
          local_token_budget INTEGER NOT NULL, context_summary TEXT NOT NULL,
          selected_role TEXT NOT NULL DEFAULT 'executor'
        );
        CREATE TABLE IF NOT EXISTS demands(
          id INTEGER PRIMARY KEY, title TEXT NOT NULL, details TEXT NOT NULL,
          source_kind TEXT NOT NULL, source_label TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'available', created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS production_runs(
          id INTEGER PRIMARY KEY, status TEXT NOT NULL, phase TEXT NOT NULL,
          selected_demand_id INTEGER REFERENCES demands(id),
          guide TEXT, artifact TEXT, evaluation TEXT,
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS production_items(
          run_id INTEGER NOT NULL REFERENCES production_runs(id),
          demand_id INTEGER NOT NULL REFERENCES demands(id),
          score REAL, rationale TEXT,
          PRIMARY KEY(run_id,demand_id)
        );
        CREATE TABLE IF NOT EXISTS role_handoffs(
          id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES production_runs(id),
          role TEXT NOT NULL, requested_class TEXT NOT NULL,
          actual_provider TEXT NOT NULL, input_summary TEXT NOT NULL,
          output TEXT NOT NULL, rationale TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS production_decisions(
          id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL UNIQUE REFERENCES production_runs(id),
          approved INTEGER NOT NULL, feedback TEXT NOT NULL, decided_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS agent_conversations(
          id INTEGER PRIMARY KEY, goal_id INTEGER REFERENCES goals(id), created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS agent_turns(
          id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL REFERENCES agent_conversations(id),
          user_message TEXT NOT NULL, complexity TEXT NOT NULL, risk TEXT NOT NULL,
          requested_route TEXT NOT NULL, actual_provider TEXT NOT NULL,
          route_reason TEXT NOT NULL, estimated_input_tokens INTEGER NOT NULL,
          proposal TEXT NOT NULL, status TEXT NOT NULL, result TEXT, feedback TEXT,
          created_at TEXT NOT NULL, decided_at TEXT, completed_at TEXT,
          model TEXT, input_tokens INTEGER, output_tokens INTEGER, latency_ms INTEGER
        );
        CREATE TABLE IF NOT EXISTS benchmark_runs(
          id INTEGER PRIMARY KEY, case_id TEXT NOT NULL, criteria TEXT NOT NULL,
          status TEXT NOT NULL, requested_route TEXT NOT NULL, actual_provider TEXT NOT NULL,
          baseline_result TEXT, baseline_checks TEXT, turn_id INTEGER REFERENCES agent_turns(id),
          checks TEXT, passed INTEGER, detail TEXT,
          human_accepted INTEGER, human_note TEXT,
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE UNIQUE INDEX IF NOT EXISTS benchmark_turn_once ON benchmark_runs(turn_id);
        INSERT OR IGNORE INTO goal_policies(goal_id,task_type,complexity,risk,local_token_budget,context_summary)
          SELECT id,'hypothesis_brief','low','low',64,substr(title,1,200) FROM goals;
        INSERT OR IGNORE INTO skill_versions(skill_id,version,source_goal_id,preconditions,acceptance,procedure,created_at)
          SELECT s.id,s.version,s.goal_id,
          'Caso fictício; sem dados pessoais ou contato externo',
          'Marcar simulação; indicar incerteza; pedir revisão humana',
          s.procedure,datetime('now') FROM skills s;
        """)
        columns = {r[1] for r in db.execute("PRAGMA table_info(model_usage)")}
        if "token_counts_known" not in columns:
            db.execute("ALTER TABLE model_usage ADD COLUMN token_counts_known INTEGER NOT NULL DEFAULT 1")
            db.execute("UPDATE model_usage SET token_counts_known=0 WHERE provider='ollama' AND outcome!='ok'")
        policy_columns = {r[1] for r in db.execute("PRAGMA table_info(goal_policies)")}
        if "selected_role" not in policy_columns:
            db.execute("ALTER TABLE goal_policies ADD COLUMN selected_role TEXT NOT NULL DEFAULT 'executor'")
        db.execute("UPDATE goal_policies SET selected_role='avaliador' WHERE task_type='quality_review' AND selected_role!='avaliador'")
        production_columns = {r[1] for r in db.execute("PRAGMA table_info(production_runs)")}
        if "mode" in production_columns:
            # Preserva o registro da ponte antiga sem mantê-lo à espera de importação manual.
            db.execute("UPDATE production_runs SET status='paused_unsupported' WHERE mode='codex_manual' AND status='waiting_codex'")
        agent_columns = {r[1] for r in db.execute("PRAGMA table_info(agent_turns)")}
        for name in ("model", "input_tokens", "output_tokens", "latency_ms"):
            if name not in agent_columns:
                db.execute(f"ALTER TABLE agent_turns ADD COLUMN {name} {'TEXT' if name == 'model' else 'INTEGER'}")


def rows(db, sql, args=()):
    return [dict(r) for r in db.execute(sql, args).fetchall()]


def event(db, goal_id, kind, detail):
    db.execute("INSERT INTO events(goal_id,kind,detail,created_at) VALUES(?,?,?,?)",
               (goal_id, kind, detail, now()))


def export_json():
    with connect() as db:
        names = ("goals", "opportunities", "tasks", "events", "approvals", "memories", "skills", "model_usage", "messages", "exercise_evaluations", "projects", "deliverables", "feedback", "skill_versions", "skill_runs", "goal_policies", "demands", "production_runs", "production_items", "role_handoffs", "production_decisions", "agent_conversations", "agent_turns", "benchmark_runs")
        data = {name: rows(db, f"SELECT * FROM {name}") for name in names}
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='codex_requests'").fetchone():
            data["legacy_codex_requests"] = rows(db, "SELECT * FROM codex_requests")
        return data
