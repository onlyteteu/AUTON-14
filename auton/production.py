"""Linha de produção interna com passagens verificáveis entre papéis lógicos."""
from . import storage


def add_demand(title, details, source_kind="simulated", source_label="Exercício interno"):
    title, details, source_label = title.strip(), details.strip(), source_label.strip()
    if not 3 <= len(title) <= 200 or not 10 <= len(details) <= 2000:
        raise ValueError("Título: 3–200; detalhes: 10–2000 caracteres")
    if source_kind not in ("simulated", "owner_supplied") or not 3 <= len(source_label) <= 200:
        raise ValueError("Origem inválida")
    with storage.connect() as db:
        cur = db.execute("INSERT INTO demands(title,details,source_kind,source_label,created_at) VALUES(?,?,?,?,?)",
                         (title, details, source_kind, source_label, storage.now()))
        return cur.lastrowid


def start(mode="baseline"):
    if mode not in ("baseline", "codex_manual"):
        raise ValueError("Modo inválido")
    with storage.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        demand_ids = [r[0] for r in db.execute("SELECT id FROM demands WHERE status='available' ORDER BY id")]
        if not demand_ids:
            raise ValueError("Adicione ao menos uma demanda antes de iniciar")
        if mode == "codex_manual" and len(demand_ids) > 20:
            raise ValueError("Pedido Codex limitado a 20 demandas; divida a entrada em lotes")
        if mode == "codex_manual":
            from .codex_bridge import make_prompt
            make_prompt(db.execute("SELECT * FROM demands WHERE status='available' ORDER BY id").fetchall())
        stamp = storage.now()
        cur = db.execute("INSERT INTO production_runs(status,phase,mode,created_at,updated_at) VALUES(?,?,?,?,?)",
                         ("running", "collect", mode, stamp, stamp))
        for did in demand_ids:
            db.execute("INSERT INTO production_items(run_id,demand_id) VALUES(?,?)", (cur.lastrowid, did))
        return cur.lastrowid


def handoff(db, run_id, role, requested, summary, output, rationale, provider="deterministic_baseline"):
    db.execute("INSERT INTO role_handoffs(run_id,role,requested_class,actual_provider,input_summary,output,rationale,created_at) VALUES(?,?,?,?,?,?,?,?)",
               (run_id, role, requested, provider, summary[:300], output[:4000], rationale, storage.now()))


def tick(run_id=None):
    with storage.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        run = db.execute("SELECT * FROM production_runs WHERE id=?", (run_id,)).fetchone() if run_id else db.execute("SELECT * FROM production_runs WHERE status='running' ORDER BY id LIMIT 1").fetchone()
        if not run or run["status"] != "running":
            return False
        rid, phase = run["id"], run["phase"]
        items = db.execute("SELECT d.*,i.score FROM production_items i JOIN demands d ON d.id=i.demand_id WHERE i.run_id=? ORDER BY d.id", (rid,)).fetchall()
        if phase == "collect":
            summary = "; ".join(f"#{d['id']} {d['title'][:60]}" for d in items)[:300]
            handoff(db, rid, "coletor", "economical", "Demandas inseridas pelo proprietário",
                    summary, "Inventário interno; nenhuma busca externa foi feita.")
            if run["mode"] == "codex_manual":
                from .codex_bridge import prepare
                prepare(db, rid, items)
                db.execute("UPDATE production_runs SET status='waiting_codex',phase='codex_wait',updated_at=? WHERE id=?", (storage.now(), rid))
                return True
            next_phase = "curate"
        elif phase == "curate":
            for d in items:
                score = round(min(len(d["details"]) / 200, 1) + (0.25 if d["source_kind"] == "owner_supplied" else 0), 3)
                db.execute("UPDATE production_items SET score=?,rationale=? WHERE run_id=? AND demand_id=?",
                           (score, "Completude da descrição + origem declarada; NÃO mede demanda de mercado.", rid, d["id"]))
            chosen = max(items, key=lambda d: (min(len(d["details"]) / 200, 1) + (0.25 if d["source_kind"] == "owner_supplied" else 0), -d["id"]))
            db.execute("UPDATE production_runs SET selected_demand_id=? WHERE id=?", (chosen["id"], rid))
            handoff(db, rid, "curador", "capable", "; ".join(d["title"][:50] for d in items),
                    f"Selecionada #{chosen['id']}: {chosen['title']}",
                    "Modelo capaz ainda não conectado. Baseline determinístico de completude; seleção requer revisão humana.")
            next_phase = "guide"
        elif phase == "guide":
            d = next(d for d in items if d["id"] == run["selected_demand_id"])
            guide = (f"GUIA INTERNO SIMULADO — demanda #{d['id']}: {d['title']}\n"
                     f"Problema declarado: {d['details'][:600]}\n"
                     "1. Confirmar quem tem o problema e obter evidência autorizada.\n"
                     "2. Definir escopo, entradas, saídas e critérios de aceite com o proprietário.\n"
                     "3. Produzir amostra interna sem contato externo ou código não isolado.\n"
                     "4. Testar a amostra e registrar falhas, tempo e custo.\n"
                     "5. Pedir revisão humana antes de qualquer oferta ou entrega externa.\n"
                     "Lacunas: comprador, demanda, preço e viabilidade ainda não validados.")
            db.execute("UPDATE production_runs SET guide=? WHERE id=?", (guide, rid))
            handoff(db, rid, "planejador", "capable", f"Demanda #{d['id']}; detalhes limitados a 600 caracteres",
                    guide, "Guia baseline; nenhum modelo forte foi usado e fatos externos permanecem desconhecidos.")
            next_phase = "build"
        elif phase == "build":
            d = next(d for d in items if d["id"] == run["selected_demand_id"])
            received_steps = "\n".join(line for line in (run["guide"] or "").splitlines() if line[:2] in ("1.", "2.", "3.", "4.", "5."))
            artifact = (f"AMOSTRA INTERNA SIMULADA — {d['title']}\n"
                        "Escopo inicial: organizar o problema declarado e preparar validação.\n"
                        f"Entrada: {d['details'][:400]}\n"
                        f"Passos recebidos do planejador:\n{received_steps}\n"
                        "Saída: ficha de escopo e checklist, sem contato externo.\n"
                        "Checklist: origem identificada; incertezas marcadas; guia seguido; revisão humana pendente.")
            db.execute("UPDATE production_runs SET artifact=? WHERE id=?", (artifact, rid))
            handoff(db, rid, "construtor", "economical", (run["guide"] or "")[:300], artifact,
                    "Execução determinística permitida; nenhum código gerado foi executado.")
            next_phase = "evaluate"
        elif phase == "evaluate":
            passed = bool(run["guide"] and run["artifact"] and "Lacunas:" in run["guide"] and
                          "Checklist:" in run["artifact"] and "Passos recebidos do planejador:" in run["artifact"] and
                          "1. " in run["artifact"])
            evaluation = "Estrutura interna passou; qualidade e demanda reais não foram verificadas." if passed else "Estrutura interna incompleta."
            db.execute("UPDATE production_runs SET evaluation=? WHERE id=?", (evaluation, rid))
            handoff(db, rid, "avaliador", "economical", "Guia e amostra internos", evaluation,
                    "Checagem determinística de campos; revisão humana obrigatória.")
            if not passed:
                db.execute("UPDATE production_runs SET status='failed',updated_at=? WHERE id=?", (storage.now(), rid))
                return True
            next_phase = "review"
        elif phase == "review":
            db.execute("UPDATE production_runs SET status='waiting_review',phase='done',updated_at=? WHERE id=?", (storage.now(), rid))
            return True
        else:
            return False
        db.execute("UPDATE production_runs SET phase=?,updated_at=? WHERE id=?", (next_phase, storage.now(), rid))
        return True


def review(run_id, approved, feedback):
    with storage.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        run = db.execute("SELECT status FROM production_runs WHERE id=?", (run_id,)).fetchone()
        if not run or run["status"] != "waiting_review":
            raise ValueError("Execução não aguarda revisão")
        db.execute("INSERT INTO production_decisions(run_id,approved,feedback,decided_at) VALUES(?,?,?,?)",
                   (run_id, int(approved), feedback[:2000], storage.now()))
        db.execute("UPDATE production_runs SET status=?,updated_at=? WHERE id=?",
                   ("completed_internal" if approved else "rejected", storage.now(), run_id))
