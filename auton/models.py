import json
import os
from time import monotonic
from urllib.request import Request, urlopen


def fallback(title):
    return (f"Exercício simulado para: {title}. Hipótese de comprador: pessoa ou equipe com processo repetitivo. "
            "Perguntas antes de qualquer oferta: quem sofre o problema, frequência, orçamento e alternativa atual. "
            "Próximo passo permitido: revisar este rascunho com Matheus. Nenhuma demanda ou preço foi validado.")


def route(difficulty, risk, budget_usd, quality_failures, local_model):
    if risk == "high":
        return "blocked", "Risco alto requer decisão humana; nenhum modelo é chamado."
    if budget_usd <= 0 or not local_model:
        return "deterministic", "Orçamento externo zero ou modelo local indisponível; procedimento determinístico."
    if difficulty == "low" and quality_failures == 0:
        return "deterministic", "Tarefa simples e sem falhas anteriores; poupa inferência."
    return "ollama", "Complexidade ou falha anterior justifica modelo local; sem API paga."


def draft(title, difficulty="low", risk="low", budget_usd=0, quality_failures=0):
    model = os.environ.get("AUTON_OLLAMA_MODEL", "").strip()
    provider, rationale = route(difficulty, risk, budget_usd, quality_failures, model)
    if provider == "blocked":
        return None, provider, "none", 0, 0, 0, "blocked", rationale
    if provider == "deterministic":
        return fallback(title), provider, "template-v1", 0, 0, 0, "ok", rationale
    prompt = ("Treinamento SIMULADO. Crie rascunho curto em português. Não alegue pesquisa, "
              "clientes, receita ou fatos externos. Indique incertezas e revisão humana. Objetivo: " + title[:400])
    payload = json.dumps({"model": model, "stream": False, "messages": [{"role": "user", "content": prompt}]}).encode()
    req = Request("http://127.0.0.1:11434/api/chat", payload, {"Content-Type": "application/json"})
    start = monotonic()
    try:
        with urlopen(req, timeout=20) as response:
            data = json.load(response)
        content = data["message"]["content"][:4000]
        if len(content.strip()) < 40 or "simulad" not in content.lower():
            raise ValueError("Resposta não passou pela checagem mínima")
        return (content, provider, model, int(data.get("prompt_eval_count", 0)),
                int(data.get("eval_count", 0)), int((monotonic()-start)*1000), "ok", rationale)
    except Exception:
        return (fallback(title), "deterministic", "template-v1", 0, 0,
                int((monotonic()-start)*1000), "fallback", "Ollama falhou ou resposta insuficiente; " + rationale)
