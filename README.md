# Auton 14

Central pessoal e privada para treinar um ciclo operacional: objetivo persistente → próxima ação permitida → evidência → avaliação → revisão humana → memória. A primeira versão usa **exercícios fictícios**. Não pesquisa clientes, não envia mensagens e não gera receita.

## Iniciar no Windows

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn auton.api:app --host 127.0.0.1 --port 8765
```

Abra <http://127.0.0.1:8765>. O painel pedirá o token local. Em outro terminal, dentro desta pasta:

```powershell
Get-Content .auton\token
```

O token e o banco ficam em `.auton/`, fora do Git. O servidor só deve ser iniciado em `127.0.0.1`. Para encerrar, `Ctrl+C`. Com o processo rodando, o worker avança um passo por segundo e retoma objetivos incompletos após reinício.

## Testar

```powershell
.\.venv\Scripts\python -m unittest discover -s tests -v
```

## Modelo local opcional

Sem configuração, o briefing usa um procedimento determinístico de custo zero. Para permitir Ollama local em tarefas mais difíceis, antes de iniciar o servidor:

```powershell
$env:AUTON_OLLAMA_MODEL = "qwen3:4b-instruct"
```

O roteador escolhe o procedimento determinístico para tarefas simples; tarefas acima de 120 caracteres, ou com falha anterior registrada, podem usar o modelo local. Não há integração com API paga. A justificativa, tokens reportados, latência, resultado e custo monetário aparecem no painel. Falha do Ollama volta ao procedimento determinístico. O limite lógico de orçamento habilita apenas inferência local; o custo monetário registrado é zero, não uma estimativa de eletricidade.

## Dados e backup

`GET /api/export` devolve JSON das tabelas com o token no cabeçalho `x-auton-token`. Também é possível copiar `.auton/` com o servidor parado. O banco usa SQLite/WAL. Não versione o token nem dados pessoais. O documento mestre original permanece na raiz.

## Limites atuais

- A conversa guarda histórico e dá orientação, mas não interpreta intenções nem executa comandos.
- A avaliação é textual e básica; a aprovação significa apenas revisão do exercício.
- A skill permanece **candidata**. Não há promoção automática, reutilização comprovada nem fine-tuning.
- Sem sandbox de sistema, código gerado, shell, navegação e integrações externas ficam bloqueados. Um `venv` não isola o host.
- A autenticação por token protege a API local; não há acesso remoto, múltiplos usuários ou TLS.
- O worker funciona enquanto o processo da aplicação está aberto; serviço automático do Windows ainda não foi configurado.

Veja [arquitetura](docs/architecture.md), [segurança](docs/security.md), [roteiro](docs/roadmap.md) e [diário](docs/progress.md).
