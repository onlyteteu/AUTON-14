# Diário

## 21/12/2026 — primeira implementação

- Documento mestre lido integralmente e preservado.
- Criados backend, banco SQLite, worker, painel, token local, roteador de modelos, fluxo simulado e testes.
- Dependências instaladas apenas em `.venv`.
- `python -m unittest discover -s tests -v`: 4 testes passaram após correção do fechamento das conexões SQLite no Windows.
- Servidor Uvicorn iniciado em `127.0.0.1:8765`; `GET /` retornou 200. Objetivo criado pela API real chegou a `waiting_approval`, com 1 aprovação pendente e 7 eventos após 8 segundos.
- Chamada opcional a `qwen3:4b-instruct` no Ollama local foi tentada; atingiu o timeout de 20 segundos e voltou ao procedimento determinístico. Não houve resposta do modelo a validar.
- A central está disponível nesta sessão em `http://127.0.0.1:8765`; a aplicação não tem serviço de inicialização automática.
