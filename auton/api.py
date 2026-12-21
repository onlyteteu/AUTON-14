import asyncio
import hmac
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import backup, engine, exercises, skills, storage


async def worker():
    while True:
        try:
            await asyncio.to_thread(engine.tick)
        except Exception:
            pass  # A etapa permanece no banco e pode ser retomada.
        await asyncio.sleep(1)


@asynccontextmanager
async def lifespan(app):
    storage.init()
    task = asyncio.create_task(worker())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(title="Auton 14", lifespan=lifespan, docs_url=None, redoc_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    host = request.url.hostname
    client_host = request.client.host if request.client else None
    if host not in ("127.0.0.1", "localhost", "testserver") or client_host not in ("127.0.0.1", "::1", "testclient"):
        return JSONResponse({"error": "Acesso local apenas"}, status_code=403)
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if origin and origin not in ("http://127.0.0.1:8765", "http://localhost:8765"):
            return JSONResponse({"error": "Origem bloqueada"}, status_code=403)
    if request.url.path == "/" and request.method == "GET":
        return await call_next(request)
    storage.init()
    expected = (storage.DATA / "token").read_text(encoding="utf-8")
    supplied = request.headers.get("x-auton-token", "")
    if not hmac.compare_digest(supplied, expected):
        return JSONResponse({"error": "Token local necessário"}, status_code=401)
    return await call_next(request)


class GoalInput(BaseModel):
    title: str = Field(min_length=3, max_length=400)
    task_type: Literal["hypothesis_brief", "quality_review"] = "hypothesis_brief"
    complexity: Literal["low", "medium", "high"] = "low"
    risk: Literal["low", "medium", "high"] = "low"
    local_token_budget: int = Field(default=64, ge=0, le=64)


class MessageInput(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class EvaluationInput(BaseModel):
    response: str = Field(min_length=1, max_length=4000)


class DecisionInput(BaseModel):
    feedback: str = Field(default="", max_length=2000)


class RehearsalInput(BaseModel):
    case_title: str = Field(min_length=3, max_length=200)


@app.get("/")
def index():
    return FileResponse(Path(__file__).parent.parent / "console" / "index.html")


@app.get("/api/state")
def state():
    with storage.connect() as db:
        return {name: storage.rows(db, f"SELECT * FROM {name} ORDER BY {'goal_id' if name == 'goal_policies' else 'id'} DESC LIMIT 100") for name in
                ("goals", "goal_policies", "opportunities", "tasks", "events", "approvals", "memories", "skills", "model_usage", "messages", "exercise_evaluations", "projects", "deliverables", "feedback", "skill_versions", "skill_runs")}


@app.post("/api/skills/{skill_id}/rehearse")
def rehearse(skill_id: int, data: RehearsalInput):
    try:
        return skills.rehearse(skill_id, data.case_title)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.get("/api/exercises")
def exercise_cases():
    return [{"id": case_id, "prompt": values[0], "expected": values[1]}
            for case_id, values in exercises.CASES.items()]


@app.post("/api/exercises/{case_id}")
def run_exercise(case_id: str):
    try:
        return exercises.run_case(case_id)
    except ValueError as e:
        raise HTTPException(404, str(e)) from e


@app.post("/api/exercises/{case_id}/evaluate")
def evaluate_exercise(case_id: str, data: EvaluationInput):
    try:
        return exercises.evaluate(case_id, data.response)
    except ValueError as e:
        raise HTTPException(404, str(e)) from e


@app.post("/api/goals")
def create_goal(data: GoalInput):
    try:
        return {"id": engine.create_goal(data.title, data.task_type, data.complexity, data.risk, data.local_token_budget)}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/goals/{goal_id}/cancel")
def cancel(goal_id: int):
    try:
        engine.cancel(goal_id)
        return {"ok": True}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/approvals/{approval_id}/{decision}")
def decide(approval_id: int, decision: str, data: DecisionInput | None = None):
    if decision not in ("approve", "reject"):
        raise HTTPException(400, "Decisão inválida")
    try:
        engine.decide(approval_id, decision == "approve", data.feedback if data else "")
        return {"ok": True}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/messages")
def message(data: MessageInput):
    content = data.content.strip()
    with storage.connect() as db:
        db.execute("INSERT INTO messages(role,content,created_at) VALUES(?,?,?)", ("user", content, storage.now()))
        answer = ("Posso transformar isso em um objetivo de treinamento simulado pelo formulário acima. "
                  "Nesta versão, a conversa não executa comandos nem pesquisa fora do projeto.")
        db.execute("INSERT INTO messages(role,content,created_at) VALUES(?,?,?)", ("auton", answer, storage.now()))
    return {"reply": answer}


@app.get("/api/export")
def export():
    return storage.export_json()


@app.post("/api/backup")
def create_backup():
    path = backup.create_backup()
    return {"file": path.name, "verified": True, "location": ".auton/backups"}
