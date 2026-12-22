import asyncio
import hmac
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from . import agent, backup, benchmarks, engine, exercises, handoff_lab, production, siwc, skills, storage, training_policy


async def worker():
    while True:
        try:
            await asyncio.to_thread(engine.tick)
            await asyncio.to_thread(production.tick)
            await asyncio.to_thread(agent.tick)
            await asyncio.to_thread(handoff_lab.tick)
            await asyncio.to_thread(benchmarks.tick)
        except Exception:
            pass  # A etapa permanece no banco e pode ser retomada.
        await asyncio.sleep(1)


@asynccontextmanager
async def lifespan(app):
    storage.init()
    siwc.restore()
    agent.recover()
    task = asyncio.create_task(worker())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(title="Auton 14", lifespan=lifespan, docs_url=None, redoc_url=None)


class TrainingPreference(BaseModel):
    automatic: bool


@app.get('/api/training-preference')
def training_preference():
    with storage.connect() as db:
        return {'automatic': training_policy.enabled(db)}


@app.post('/api/training-preference')
def update_training_preference(data: TrainingPreference):
    training_policy.set_enabled(data.automatic)
    return {'automatic': data.automatic}


class HandoffInput(BaseModel):
    mode: Literal["fake", "local"] = "fake"
    risk: Literal["low", "high"] = "low"


class HandoffProposal(BaseModel):
    model: str = Field(min_length=1, max_length=100)


@app.post("/api/handoff-lab/propose")
def handoff_propose(data: HandoffProposal):
    try:
        return {"turn_id": handoff_lab.propose(data.model)}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/handoff-lab")
def handoff_history():
    return handoff_lab.history()


@app.post("/api/handoff-lab")
def handoff_run(data: HandoffInput):
    try:
        return handoff_lab.run(data.mode, data.risk)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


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
    if request.url.path in ("/", "/auth/callback") and request.method == "GET":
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


class AgentConversationInput(BaseModel):
    goal_id: int | None = None


class AgentMessageInput(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
    complexity: Literal["low", "medium", "high"] = "low"
    risk: Literal["low", "medium", "high"] = "low"
    mode: Literal["simulate", "live"] = "simulate"
    model: str | None = Field(default=None, max_length=100)


class AgentDecisionInput(BaseModel):
    feedback: str = Field(default="", max_length=2000)


class BenchmarkStartInput(BaseModel):
    model: str | None = Field(default=None, max_length=100)


class BenchmarkReviewInput(BaseModel):
    accepted: bool
    note: str = Field(default="", max_length=2000)


class EvaluationInput(BaseModel):
    response: str = Field(min_length=1, max_length=4000)


class DecisionInput(BaseModel):
    feedback: str = Field(default="", max_length=2000)


class RehearsalInput(BaseModel):
    case_title: str = Field(min_length=3, max_length=200)


class DemandInput(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    details: str = Field(min_length=10, max_length=2000)
    source_kind: Literal["simulated", "owner_supplied"] = "simulated"
    source_label: str = Field(default="Exercício interno", min_length=3, max_length=200)


class ProductionReviewInput(BaseModel):
    approved: bool
    feedback: str = Field(default="", max_length=2000)


@app.get("/")
def index():
    return FileResponse(Path(__file__).parent.parent / "console" / "index.html")


@app.get("/api/state")
def state():
    with storage.connect() as db:
        return {name: storage.rows(db, f"SELECT * FROM {name} ORDER BY {'goal_id' if name == 'goal_policies' else 'run_id' if name == 'production_items' else 'id'} DESC LIMIT 100") for name in
                ("goals", "goal_policies", "opportunities", "tasks", "events", "approvals", "memories", "skills", "model_usage", "messages", "exercise_evaluations", "projects", "deliverables", "feedback", "skill_versions", "skill_runs", "demands", "production_runs", "production_items", "role_handoffs", "production_decisions", "agent_conversations", "agent_turns", "benchmark_runs")}


@app.get("/api/benchmarks")
def benchmark_cases():
    return [{"id": key, "title": case["title"], "complexity": case["complexity"],
             "risk": case["risk"], "criteria": case["criteria"]} for key, case in benchmarks.CASES.items()]


@app.post("/api/benchmarks/{case_id}")
def run_benchmark(case_id: str, data: BenchmarkStartInput | None = None):
    try:
        return {"id": benchmarks.start(case_id, data.model if data else None)}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/benchmarks/{run_id}/review")
def review_benchmark(run_id: int, data: BenchmarkReviewInput):
    try:
        benchmarks.review(run_id, data.accepted, data.note)
        return {"ok": True}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/benchmarks/{case_id}/assess/{turn_id}")
def assess_benchmark_turn(case_id: str, turn_id: int):
    try:
        return {"id": benchmarks.assess_existing_turn(case_id, turn_id)}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.get("/api/agent/status")
def agent_status():
    return {**siwc.status(), "simulation_available": True}


@app.post("/api/siwc/start")
def siwc_start():
    return {"authorization_url": siwc.start()}


@app.get("/auth/callback")
def siwc_callback(state: str = "", code: str | None = None, client_id: str | None = None, error: str | None = None):
    try:
        siwc.finish(state, code, client_id, error)
        return HTMLResponse("<h1>Auton 14 conectado</h1><p><a href='http://127.0.0.1:8765/'>Voltar à central</a>. Esta aba pode ser fechada.</p>")
    except Exception:
        return HTMLResponse("<h1>Autorização não concluída</h1><p>Volte à central e tente novamente.</p>", status_code=400)


@app.get("/api/siwc/models")
def siwc_models():
    try:
        return siwc.models()
    except Exception:
        raise HTTPException(503, "Modelos indisponíveis; verifique a sessão na central")


@app.post("/api/siwc/disconnect")
def siwc_disconnect():
    return siwc.disconnect()


@app.post("/api/agent/conversations")
def create_agent_conversation(data: AgentConversationInput):
    try:
        return {"id": agent.create_conversation(data.goal_id)}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/agent/conversations/{conversation_id}/messages")
def send_agent_message(conversation_id: int, data: AgentMessageInput):
    try:
        return {"turn_id": agent.send(conversation_id, data.content, data.complexity, data.risk, data.mode, data.model)}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/agent/turns/{turn_id}/{decision}")
def decide_agent_turn(turn_id: int, decision: str, data: AgentDecisionInput | None = None):
    try:
        return {"status": agent.decide(turn_id, decision, data.feedback if data else "")}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/demands")
def add_demand(data: DemandInput):
    try:
        return {"id": production.add_demand(data.title, data.details, data.source_kind, data.source_label)}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/production")
def start_production():
    try:
        return {"id": production.start()}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/production/{run_id}/review")
def review_production(run_id: int, data: ProductionReviewInput):
    try:
        production.review(run_id, data.approved, data.feedback)
        return {"ok": True}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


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


@app.get("/api/export")
def export():
    return storage.export_json()


@app.post("/api/backup")
def create_backup():
    path = backup.create_backup()
    return {"file": path.name, "verified": True, "location": ".auton/backups"}
