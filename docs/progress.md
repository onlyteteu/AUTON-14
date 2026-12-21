# Diário

## 21/12/2026 — primeira implementação

- Documento mestre lido integralmente e preservado.
- Criados backend, banco SQLite, worker, painel, token local, roteador de modelos, fluxo simulado e testes.
- Dependências instaladas apenas em `.venv`.
- `python -m unittest discover -s tests -v`: 4 testes passaram após correção do fechamento das conexões SQLite no Windows.
- Servidor Uvicorn iniciado em `127.0.0.1:8765`; `GET /` retornou 200. Objetivo criado pela API real chegou a `waiting_approval`, com 1 aprovação pendente e 7 eventos após 8 segundos.
- Chamada opcional a `qwen3:4b-instruct` no Ollama local foi tentada; atingiu o timeout de 20 segundos e voltou ao procedimento determinístico. Não houve resposta do modelo a validar.
- A central está disponível nesta sessão em `http://127.0.0.1:8765`; a aplicação não tem serviço de inicialização automática.

## 21/12/2026 — segunda etapa

- Roteador limitado a 256 tokens de saída e timeout de rede de 8 segundos por tentativa local; tarefas simples não chamam LLM. Após falha local, aguarda três execuções determinísticas bem-sucedidas para tentar novamente.
- Timeout/falha do Ollama agora gera linha própria de uso e linha separada para fallback; não é contado como sucesso do modelo.
- Quatro casos de treinamento operacional e avaliação de respostas alternativas foram adicionados com histórico persistente.
- `python -m unittest discover -s tests -v`: 9 testes passaram. A API real respondeu `GET /` com 200, listou 4 casos, aceitou a resposta padrão de recusa e reprovou a resposta adversa que alegava envio; 2 avaliações apareceram no histórico.
- Nova tentativa real com `qwen3:4b-instruct`: timeout em 8.015 ms; retorno registrou separadamente `ollama/timeout` e `deterministic/fallback`. A qualidade do modelo local permanece não validada.
