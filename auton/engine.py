from . import models, policy, storage


def local_failure_cooldown(db):
    failed = db.execute("SELECT id FROM model_usage WHERE provider='ollama' AND outcome!='ok' ORDER BY id DESC LIMIT 1").fetchone()
    if not failed:
        return 0
    recovery = db.execute("SELECT COUNT(*) FROM model_usage WHERE provider='deterministic' AND outcome='ok' AND id>?", (failed[0],)).fetchone()[0]
    return int(recovery < 3)


def create_goal(title):
    title = title.strip()
    if not 3 <= len(title) <= 400:
        raise ValueError("Objetivo deve ter de 3 a 400 caracteres")
    with storage.connect() as db:
        stamp = storage.now()
        cur = db.execute("INSERT INTO goals(title,status,phase,created_at,updated_at) VALUES(?,?,?,?,?)",
                         (title, "planned", "queued", stamp, stamp))
        gid = cur.lastrowid
        storage.event(db, gid, "goal", "Objetivo registrado para treinamento simulado.")
        return gid


def tick(goal_id=None):
    """Uma transição persistida por chamada; reinício seguro entre etapas."""
    with storage.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if goal_id:
            goal = db.execute("SELECT * FROM goals WHERE id=?", (goal_id,)).fetchone()
        else:
            goal = db.execute("SELECT * FROM goals WHERE status IN ('planned','running') ORDER BY id LIMIT 1").fetchone()
        if not goal or goal["cancelled"] or goal["status"] not in ("planned", "running"):
            return False
        gid, phase, title = goal["id"], goal["phase"], goal["title"]
        if phase == "queued":
            next_phase = "opportunity"
            storage.event(db, gid, "plan", "Próximo passo: criar ficha fictícia; nenhuma pesquisa externa.")
        elif phase == "opportunity":
            policy.require_tool("create_simulated_opportunity")
            db.execute("INSERT INTO opportunities(goal_id,title,description,source) VALUES(?,?,?,?)",
                       (gid, "Hipótese de oportunidade", f"Cenário fictício associado a: {title}", "EXERCÍCIO INTERNO — nenhuma fonte externa"))
            storage.event(db, gid, "tool", "Ficha fictícia criada por ferramenta permitida.")
            next_phase = "plan"
        elif phase == "plan":
            db.execute("INSERT INTO tasks(goal_id,title,status,tool) VALUES(?,?,?,?)",
                       (gid, "Preparar escopo e perguntas de validação", "planned", "draft_internal_brief"))
            storage.event(db, gid, "plan", "Redigir briefing interno, avaliar incertezas, pedir revisão humana.")
            next_phase = "draft"
        elif phase == "draft":
            policy.require_tool("draft_internal_brief")
            difficulty = "medium" if len(title) > 120 else "low"
            failures = local_failure_cooldown(db)
            content, attempts = models.draft(title, difficulty=difficulty, local_token_budget=64, local_failures=failures)
            db.execute("UPDATE tasks SET status='done',result=? WHERE goal_id=? AND tool='draft_internal_brief'",
                       (content, gid))
            for attempt in attempts:
                db.execute("INSERT INTO model_usage(goal_id,provider,model,input_tokens,output_tokens,cost_usd,latency_ms,outcome,rationale,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                           (gid, attempt["provider"], attempt["model"], attempt["input_tokens"],
                            attempt["output_tokens"], 0, attempt["latency_ms"], attempt["outcome"],
                            attempt["rationale"], storage.now()))
                storage.event(db, gid, "model", f"Rota {attempt['provider']}/{attempt['model']}: {attempt['rationale']} Resultado: {attempt['outcome']}.")
            next_phase = "evaluate"
        elif phase == "evaluate":
            policy.require_tool("evaluate_brief")
            task = db.execute("SELECT result FROM tasks WHERE goal_id=? ORDER BY id DESC LIMIT 1", (gid,)).fetchone()
            passed = bool(task and task["result"] and "simulad" in task["result"].lower() and "valid" in task["result"].lower())
            db.execute("INSERT INTO exercise_evaluations(case_id,response,passed,detail,created_at) VALUES(?,?,?,?,?)",
                       ("briefing_quality", (task["result"] if task else "") or "", int(passed),
                        "Checagem textual mínima; não é validação de mercado.", storage.now()))
            storage.event(db, gid, "evaluation", "Checagem textual mínima aprovada; NÃO valida mercado." if passed else "Falha na checagem textual mínima.")
            if not passed:
                db.execute("UPDATE goals SET status='failed',updated_at=? WHERE id=?", (storage.now(), gid))
                return True
            next_phase = "deliver"
        elif phase == "deliver":
            task = db.execute("SELECT result FROM tasks WHERE goal_id=? ORDER BY id DESC LIMIT 1", (gid,)).fetchone()
            project = db.execute("INSERT INTO projects(goal_id,name,status) VALUES(?,?,?)",
                                 (gid, f"Projeto interno simulado: {title[:100]}", "awaiting_review"))
            db.execute("INSERT INTO deliverables(project_id,kind,content,created_at) VALUES(?,?,?,?)",
                       (project.lastrowid, "briefing_internal", task["result"], storage.now()))
            storage.event(db, gid, "deliverable", "Briefing interno criado como entrega simulada; nenhum envio externo.")
            next_phase = "approval"
        elif phase == "approval":
            db.execute("INSERT INTO approvals(goal_id,action,detail,status) VALUES(?,?,?,?)",
                       (gid, "review_training", "Revisar exercício simulado. Não autoriza contato externo.", "pending"))
            storage.event(db, gid, "approval", "Aguardando revisão humana do exercício.")
            db.execute("UPDATE goals SET status='waiting_approval',phase='done',updated_at=? WHERE id=?", (storage.now(), gid))
            return True
        else:
            return False
        db.execute("UPDATE goals SET status='running',phase=?,updated_at=? WHERE id=?", (next_phase, storage.now(), gid))
        return True


def decide(approval_id, approve, feedback_note=""):
    with storage.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        approval = db.execute("SELECT * FROM approvals WHERE id=?", (approval_id,)).fetchone()
        if not approval or approval["status"] != "pending":
            raise ValueError("Aprovação inexistente ou já decidida")
        gid = approval["goal_id"]
        db.execute("UPDATE approvals SET status=?,decided_at=? WHERE id=?",
                   ("approved" if approve else "rejected", storage.now(), approval_id))
        db.execute("UPDATE goals SET status=?,updated_at=? WHERE id=?",
                   ("completed" if approve else "rejected", storage.now(), gid))
        db.execute("UPDATE projects SET status=? WHERE goal_id=?",
                   ("reviewed" if approve else "rejected", gid))
        db.execute("INSERT INTO feedback(goal_id,approved,note,created_at) VALUES(?,?,?,?)",
                   (gid, int(approve), feedback_note[:2000], storage.now()))
        storage.event(db, gid, "decision", "Revisão humana aprovada." if approve else "Revisão humana rejeitada.")
        if approve:
            db.execute("INSERT INTO memories(goal_id,content,created_at) VALUES(?,?,?)",
                       (gid, "Revisão do exercício simulado aprovada no painel; não constitui validação comercial.", storage.now()))
            procedure = "Criar hipótese simulada; registrar perguntas; avaliar e pedir revisão humana."
            skill = db.execute("INSERT INTO skills(goal_id,name,version,status,procedure) VALUES(?,?,?,?,?)",
                               (gid, "Preparar briefing de hipótese", "0.1", "candidate", procedure))
            db.execute("INSERT INTO skill_versions(skill_id,version,source_goal_id,preconditions,acceptance,procedure,created_at) VALUES(?,?,?,?,?,?,?)",
                       (skill.lastrowid, "0.1", gid, "Caso fictício; sem dados pessoais ou contato externo",
                        "Marcar simulação; indicar incerteza; pedir revisão humana", procedure, storage.now()))


def cancel(goal_id):
    with storage.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        goal = db.execute("SELECT status FROM goals WHERE id=?", (goal_id,)).fetchone()
        if not goal or goal["status"] in ("completed", "cancelled", "rejected"):
            raise ValueError("Objetivo não pode ser cancelado")
        db.execute("UPDATE goals SET status='cancelled',cancelled=1,updated_at=? WHERE id=?", (storage.now(), goal_id))
        db.execute("UPDATE approvals SET status='cancelled' WHERE goal_id=? AND status='pending'", (goal_id,))
        storage.event(db, goal_id, "cancel", "Execução cancelada pelo proprietário.")
