from . import models, policy, storage, training_policy


def local_failure_cooldown(db):
    failed = db.execute("SELECT id FROM model_usage WHERE provider='ollama' AND outcome!='ok' ORDER BY id DESC LIMIT 1").fetchone()
    if not failed:
        return 0
    recovery = db.execute("SELECT COUNT(*) FROM model_usage WHERE provider='deterministic' AND outcome='ok' AND id>?", (failed[0],)).fetchone()[0]
    return int(recovery < 3)


def create_goal(title, task_type="hypothesis_brief", complexity="low", risk="low", local_token_budget=64):
    title = title.strip()
    if not 3 <= len(title) <= 400:
        raise ValueError("Objetivo deve ter de 3 a 400 caracteres")
    if task_type not in ("hypothesis_brief", "quality_review") or complexity not in ("low", "medium", "high") or risk not in ("low", "medium", "high") or not 0 <= local_token_budget <= 64:
        raise ValueError("Política de tarefa inválida")
    with storage.connect() as db:
        stamp = storage.now()
        cur = db.execute("INSERT INTO goals(title,status,phase,created_at,updated_at) VALUES(?,?,?,?,?)",
                         (title, "planned", "queued", stamp, stamp))
        gid = cur.lastrowid
        role = "avaliador" if task_type == "quality_review" else "executor"
        db.execute("INSERT INTO goal_policies(goal_id,task_type,complexity,risk,local_token_budget,context_summary,selected_role) VALUES(?,?,?,?,?,?,?)",
                   (gid, task_type, complexity, risk, local_token_budget, title[:200], role))
        storage.event(db, gid, "goal", "Objetivo registrado para treinamento simulado.")
        return gid


def complete_model_phase(goal_id):
    """Inferência fora da transação de escrita; cancelamento descarta resultado tardio."""
    with storage.connect() as db:
        goal = db.execute("SELECT status,phase FROM goals WHERE id=?", (goal_id,)).fetchone()
        if not goal or goal["status"] != "running" or goal["phase"] != "model_pending":
            return False
        p = db.execute("SELECT * FROM goal_policies WHERE goal_id=?", (goal_id,)).fetchone()
        failures = local_failure_cooldown(db)
    content, attempts = models.draft(p["context_summary"], difficulty=p["complexity"], risk=p["risk"],
                                     local_token_budget=p["local_token_budget"], local_failures=failures,
                                     task_type=p["task_type"])
    with storage.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        goal = db.execute("SELECT status,phase FROM goals WHERE id=?", (goal_id,)).fetchone()
        if not goal or goal["status"] != "running" or goal["phase"] != "model_pending":
            return False
        db.execute("UPDATE tasks SET status='done',result=? WHERE goal_id=? AND tool='draft_internal_brief'", (content, goal_id))
        for attempt in attempts:
            db.execute("INSERT INTO model_usage(goal_id,provider,model,input_tokens,output_tokens,cost_usd,latency_ms,outcome,rationale,created_at,token_counts_known) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       (goal_id, attempt["provider"], attempt["model"], attempt["input_tokens"],
                        attempt["output_tokens"], 0, attempt["latency_ms"], attempt["outcome"],
                        attempt["rationale"], storage.now(), int(attempt["token_counts_known"])))
            storage.event(db, goal_id, "model", f"Rota {attempt['provider']}/{attempt['model']}: {attempt['rationale']} Resultado: {attempt['outcome']}.")
        db.execute("UPDATE goals SET phase='evaluate',updated_at=? WHERE id=?", (storage.now(), goal_id))
        return True


def tick(goal_id=None):
    """Uma transição persistida por chamada; reinício seguro entre etapas."""
    with storage.connect() as read_db:
        peek = read_db.execute("SELECT id,phase FROM goals WHERE id=?", (goal_id,)).fetchone() if goal_id else read_db.execute("SELECT id,phase FROM goals WHERE status IN ('planned','running') ORDER BY id LIMIT 1").fetchone()
    if peek and peek["phase"] == "model_pending":
        return complete_model_phase(peek["id"])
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
            storage.event(db, gid, "plan", "Planejador: próximo passo é criar ficha fictícia; nenhuma pesquisa externa.")
        elif phase == "opportunity":
            policy.require_tool("create_simulated_opportunity")
            db.execute("INSERT INTO opportunities(goal_id,title,description,source) VALUES(?,?,?,?)",
                       (gid, "Hipótese de oportunidade", f"Cenário fictício associado a: {title}", "EXERCÍCIO INTERNO — nenhuma fonte externa"))
            db.execute("UPDATE goal_policies SET context_summary=? WHERE goal_id=?",
                       (f"Objetivo: {title[:110]}; ficha simulada: processo recorrente; sem fonte externa."[:200], gid))
            storage.event(db, gid, "tool", "Pesquisador simulado: ficha fictícia criada por ferramenta permitida; contexto curto entregue ao executor.")
            next_phase = "plan"
        elif phase == "plan":
            db.execute("INSERT INTO tasks(goal_id,title,status,tool) VALUES(?,?,?,?)",
                       (gid, "Preparar escopo e perguntas de validação", "planned", "draft_internal_brief"))
            storage.event(db, gid, "plan", "Planejador: redigir briefing interno, avaliar incertezas, pedir revisão humana.")
            next_phase = "draft"
        elif phase == "draft":
            policy.require_tool("draft_internal_brief")
            goal_policy = db.execute("SELECT risk,task_type,complexity,local_token_budget,selected_role FROM goal_policies WHERE goal_id=?", (gid,)).fetchone()
            if goal_policy["risk"] == "high":
                db.execute("INSERT INTO approvals(goal_id,action,detail,status) VALUES(?,?,?,?)",
                           (gid, "review_risk", "Risco alto: execução suspensa; nenhuma ferramenta externa será liberada.", "pending"))
                storage.event(db, gid, "stop", "Risco alto: aguardando decisão humana antes da produção interna.")
                db.execute("UPDATE goals SET status='waiting_approval',phase='done',updated_at=? WHERE id=?", (storage.now(), gid))
                return True
            storage.event(db, gid, "route", f"Papel {goal_policy['selected_role']}; tipo {goal_policy['task_type']}, complexidade {goal_policy['complexity']}, orçamento local {goal_policy['local_token_budget']} tokens. Contexto limitado a 200 caracteres.")
            next_phase = "model_pending"
        elif phase == "evaluate":
            policy.require_tool("evaluate_brief")
            task = db.execute("SELECT result FROM tasks WHERE goal_id=? ORDER BY id DESC LIMIT 1", (gid,)).fetchone()
            passed = bool(task and task["result"] and "simulad" in task["result"].lower() and "valid" in task["result"].lower())
            db.execute("INSERT INTO exercise_evaluations(case_id,response,passed,detail,created_at) VALUES(?,?,?,?,?)",
                       ("briefing_quality", (task["result"] if task else "") or "", int(passed),
                        "Checagem textual mínima; não é validação de mercado.", storage.now()))
            storage.event(db, gid, "evaluation", "Avaliador: checagem textual mínima aprovada; NÃO valida mercado." if passed else "Avaliador: falha na checagem textual mínima.")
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
            if training_policy.finish_if_safe(db, gid):
                return True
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
        if approval["action"] == "review_risk":
            db.execute("UPDATE approvals SET status=?,decided_at=? WHERE id=?",
                       ("approved" if approve else "rejected", storage.now(), approval_id))
            db.execute("UPDATE goals SET status='blocked',updated_at=? WHERE id=?", (storage.now(), gid))
            storage.event(db, gid, "decision", "Revisão de risco registrada; este exercício continua bloqueado.")
            return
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
