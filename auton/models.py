"""Roteamento local com limites fixos e trilha de tentativas."""
import json
import os
from time import monotonic
from urllib.request import Request, urlopen

MAX_INPUT_CHARS = 400
MAX_OUTPUT_TOKENS = 64
MAX_LATENCY_MS = 100000


def fallback(title):
    return (f"Exercício simulado para: {title}. Hipótese de comprador: pessoa ou equipe com processo repetitivo. "
            "Perguntas antes de qualquer oferta: quem sofre o problema, frequência, orçamento e alternativa atual. "
            "Próximo passo permitido: revisar este rascunho com Matheus. Nenhuma demanda ou preço foi validado.")


def route(difficulty, risk, local_token_budget, local_failures, local_model, task_type="hypothesis_brief"):
    """Nenhuma rota externa. Falha local recente evita outra chamada dispendiosa."""
    if risk == "high":
        return "blocked", "Risco alto: aguardar aprovação; inferência bloqueada."
    if task_type == "quality_review":
        return "deterministic", "Revisão estruturada: rubrica determinística, sem ganho esperado do LLM."
    if difficulty == "low":
        return "deterministic", "Tarefa simples: procedimento determinístico suficiente."
    if not local_model:
        return "deterministic", "Modelo local não configurado."
    if local_token_budget < MAX_OUTPUT_TOKENS:
        return "deterministic", "Limite local de tokens insuficiente."
    if local_failures:
        return "deterministic", "Falha recente do modelo local: evitar repetição e usar procedimento determinístico."
    return "ollama", "Modelo local habilitado: uma tentativa de até 64 tokens e timeout de rede de 100 segundos."


def usage(provider, model, inp, out, latency, outcome, rationale):
    return dict(provider=provider, model=model, input_tokens=inp, output_tokens=out,
                latency_ms=latency, outcome=outcome, rationale=rationale,
                token_counts_known=not (provider == "ollama" and outcome != "ok"))


def draft(title, difficulty="low", risk="low", local_token_budget=64, local_failures=0, task_type="hypothesis_brief"):
    model = os.environ.get("AUTON_OLLAMA_MODEL", "").strip() if os.environ.get("AUTON_ENABLE_LOCAL_MODEL") == "1" else ""
    provider, rationale = route(difficulty, risk, local_token_budget, local_failures, model, task_type)
    if provider == "blocked":
        return None, [usage("policy", "none", 0, 0, 0, "blocked", rationale)]
    if provider == "deterministic":
        return fallback(title), [usage("deterministic", "template-v1", 0, 0, 0, "ok", rationale)]

    prompt = ("Treino simulado. Resuma hipótese, diga que demanda não foi validada e peça revisão humana. "
              "Sem alegar clientes. Objetivo: " + title[:200])
    payload = json.dumps({"model": model, "stream": False,
                          "options": {"num_predict": min(local_token_budget, MAX_OUTPUT_TOKENS)},
                          "messages": [{"role": "user", "content": prompt}]}).encode()
    req = Request("http://127.0.0.1:11434/api/chat", payload, {"Content-Type": "application/json"})
    start = monotonic()
    try:
        with urlopen(req, timeout=MAX_LATENCY_MS / 1000) as response:
            data = json.load(response)
        latency = int((monotonic() - start) * 1000)
        inp, out = int(data.get("prompt_eval_count", 0)), int(data.get("eval_count", 0))
        content = data["message"]["content"][:4000]
        if out > MAX_OUTPUT_TOKENS or len(content.strip()) < 40 or not all(
                term in content.lower() for term in ("simulad", "valid", "revis")):
            raise ValueError("Resposta fora do limite ou da checagem mínima")
        return content, [usage("ollama", model, inp, out, latency, "ok", rationale)]
    except Exception as exc:
        latency = int((monotonic() - start) * 1000)
        outcome = "timeout" if isinstance(exc, TimeoutError) else "invalid_or_unavailable"
        attempt = usage("ollama", model, 0, 0, latency, outcome, rationale)
        recovery = usage("deterministic", "template-v1", 0, 0, 0, "fallback",
                         f"Após {model}: {outcome}; resultado do Ollama não foi aceito.")
        return fallback(title), [attempt, recovery]
