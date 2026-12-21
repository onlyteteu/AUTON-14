"""Conversa de treinamento com proposta, aprovação e retomada persistentes.

Os provedores desta versão são locais e não possuem ferramentas de arquivo,
processo, rede ou credenciais. A interface permite trocar o provedor depois.
"""
from dataclasses import dataclass
from typing import Protocol

from . import storage


class TextProvider(Protocol):
    def propose(self, message: str) -> str: ...
    def complete(self, message: str, proposal: str) -> str: ...


@dataclass(frozen=True)
class RuleProvider:
    def propose(self, message: str) -> str:
        return "Organizar o pedido em um rascunho interno e registrar o que falta verificar. Nenhuma ação externa."

    def complete(self, message: str, proposal: str) -> str:
        return (f"RASCUNHO INTERNO SIMULADO — {message[:300]}\n"
                "Próximo passo: definir escopo e critério de aceite com Matheus. "
                "Demanda, comprador, preço e qualidade real ainda não foram verificados.")


@dataclass(frozen=True)
class FakeCapableProvider:
    """Substituto de teste. Não chama ChatGPT nem se apresenta como resposta dele."""

    def propose(self, message: str) -> str:
        return ("SIMULAÇÃO: analisar a demanda descrita, apontar incertezas e escrever "
                "um guia para amostra interna. Pedir aprovação antes de produzir o guia; "
                "não pesquisar, contatar ou executar código.")

    def complete(self, message: str, proposal: str) -> str:
        return (f"GUIA SIMULADO — pedido: {message[:300]}\n"
                "1. Separar fatos declarados de hipóteses.\n"
                "2. Definir saída interna pequena e critério de aceite.\n"
                "3. Produzir amostra textual e avaliar lacunas.\n"
                "Lacunas: fontes, comprador e viabilidade não verificados. "
                "Nenhum modelo ChatGPT foi chamado.")


PROVIDERS: dict[str, TextProvider] = {"rules": RuleProvider(), "fake_capable": FakeCapableProvider()}


def recover():
    """Após reinício, repete somente tarefas locais e idempotentes de texto."""
    with storage.connect() as db:
        db.execute("UPDATE agent_turns SET status='approved' WHERE status='running' AND actual_provider IN ('rules','fake_capable')")


def create_conversation(goal_id=None):
    with storage.connect() as db:
        if goal_id is not None and not db.execute("SELECT 1 FROM goals WHERE id=?", (goal_id,)).fetchone():
            raise ValueError("Objetivo inexistente")
        cur = db.execute("INSERT INTO agent_conversations(goal_id,created_at) VALUES(?,?)", (goal_id, storage.now()))
        return cur.lastrowid


def send(conversation_id, message, complexity="low", risk="low", mode="simulate"):
    message = message.strip()
    if not 1 <= len(message) <= 2000:
        raise ValueError("Mensagem deve ter 1–2000 caracteres")
    if complexity not in ("low", "medium", "high") or risk not in ("low", "medium", "high"):
        raise ValueError("Classificação inválida")
    if mode != "simulate":
        raise ValueError("ChatGPT desconectado; execução real indisponível")
    if risk == "high":
        raise ValueError("Risco alto bloqueado neste exercício")
    actual = "rules" if complexity == "low" else "fake_capable"
    requested = "rules" if complexity == "low" else "chatgpt_plus"
    reason = ("Pedido simples: regra local, sem inferência." if actual == "rules" else
              "Curadoria complexa pediria modelo forte; ChatGPT desconectado. Provedor fake apenas para treino.")
    with storage.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        conversation = db.execute("SELECT goal_id FROM agent_conversations WHERE id=?", (conversation_id,)).fetchone()
        if not conversation:
            raise ValueError("Conversa inexistente")
        if db.execute("SELECT 1 FROM agent_turns WHERE conversation_id=? AND status IN ('waiting_approval','approved','running')", (conversation_id,)).fetchone():
            raise ValueError("Conclua a proposta pendente antes de enviar outra mensagem")
        goal_title = ""
        if conversation["goal_id"] is not None:
            goal_title = db.execute("SELECT title FROM goals WHERE id=?", (conversation["goal_id"],)).fetchone()[0][:200]
        # Estimativa de tamanho, nunca contagem de tokens faturados ou consumidos.
        estimated = (len(message) + len(goal_title) + 3) // 4
        proposal = PROVIDERS[actual].propose(message)
        cur = db.execute("""INSERT INTO agent_turns(
            conversation_id,user_message,complexity,risk,requested_route,actual_provider,
            route_reason,estimated_input_tokens,proposal,status,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,'waiting_approval',?)""",
            (conversation_id, message, complexity, risk, requested, actual, reason, estimated, proposal, storage.now()))
        return cur.lastrowid


def decide(turn_id, decision, feedback=""):
    if decision not in ("approve", "reject", "cancel"):
        raise ValueError("Decisão inválida")
    with storage.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT status FROM agent_turns WHERE id=?", (turn_id,)).fetchone()
        if not row or row["status"] != "waiting_approval":
            raise ValueError("Proposta não aguarda decisão")
        status = "approved" if decision == "approve" else "rejected" if decision == "reject" else "cancelled"
        db.execute("UPDATE agent_turns SET status=?,feedback=?,decided_at=? WHERE id=?",
                   (status, feedback[:2000], storage.now(), turn_id))
        return status


def tick():
    """Retoma somente trabalho aprovado; nenhum código ou ferramenta externa é executado."""
    with storage.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM agent_turns WHERE status='approved' ORDER BY id LIMIT 1").fetchone()
        if not row:
            return False
        db.execute("UPDATE agent_turns SET status='running' WHERE id=?", (row["id"],))
        turn = dict(row)
    try:
        result = PROVIDERS[turn["actual_provider"]].complete(turn["user_message"], turn["proposal"])
        status = "completed"
    except Exception as exc:
        result, status = f"Falha do provedor local: {type(exc).__name__}", "failed"
    with storage.connect() as db:
        db.execute("UPDATE agent_turns SET status=?,result=?,completed_at=? WHERE id=? AND status='running'",
                   (status, result[:4000], storage.now(), turn["id"]))
    return True
