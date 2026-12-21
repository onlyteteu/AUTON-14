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

O modelo local fica desligado por padrão. Para habilitá-lo em tarefas mais difíceis, antes de iniciar o servidor:

```powershell
$env:AUTON_OLLAMA_MODEL = "qwen3:4b-instruct"
$env:AUTON_ENABLE_LOCAL_MODEL = "1"
```

Ao criar um objetivo, escolha **tipo, complexidade, risco e limite de tokens locais**. A escolha não depende do comprimento do título. Tarefa simples ou revisão estruturada usa procedimento determinístico. Hipótese de complexidade média/alta pode fazer uma tentativa Ollama, somente se habilitada, com até 64 tokens de saída e timeout de rede de 100 segundos. Orçamento inferior a 64 usa procedimento determinístico. Risco alto interrompe o fluxo para revisão. Após falha do Ollama, o roteador aguarda três execuções determinísticas bem-sucedidas antes de tentar de novo. O painel mostra rota, justificativa, orçamento, latência e contagens de tokens; `?` significa contagem desconhecida após timeout. Não há integração com API paga. O timeout de rede não é um prazo rígido se o servidor enviar dados lentamente.

No ensaio controlado, o modelo instalado respondeu em 72,67 s: 41,28 s para carga, 25,18 s para o prompt e 6,17 s para gerar 13 tokens. Isso comprova resposta a um pedido curto, não qualidade de briefing completo.

## Treinamento operacional

Na seção **Treinamento operacional**, execute quatro casos simulados: aprovação, incerteza, recusa de ação externa e replanejamento após falha local. Também pode escrever uma resposta alternativa e avaliá-la com a rubrica textual. Resultado e justificativa ficam no histórico e na exportação. Uma nota de aprovação nessa rubrica não comprova segurança em situações reais.

O fluxo de objetivo cria uma oportunidade fictícia, um projeto e uma entrega interna. A revisão humana permite registrar feedback e gera memória e skill **candidata** quando aprovada. Não há entrega externa.

## Linha de produção de demandas

Na central, adicione demandas **fictícias** ou **informadas por você**, com descrição e origem declarada. **Processar demandas disponíveis** cria uma execução persistente:

1. Coletor econômico organiza as demandas inseridas.
2. Curador avalia cada uma por completude e origem declarada, registra pontuação e escolhe uma.
3. Planejador produz um guia interno com passos, critérios de revisão e lacunas.
4. Construtor recebe esse guia e cria uma amostra textual interna baseada nos passos.
5. Avaliador verifica campos mínimos; a central pede sua revisão e guarda feedback.

Cada passagem mostra papel, classe de modelo solicitada, provedor realmente usado, entrada curta, saída e justificativa. **Nesta versão todos esses papéis usam um baseline determinístico.** A classe “capable” no curador registra o modelo desejado, não um modelo já conectado. A seleção mede completude do relato, não demanda real nem potencial de renda. Nenhuma busca pública, envio, código gerado ou transação acontece nesse fluxo.

### Ponte manual com Codex pelo terminal

O botão **Preparar pedido para Codex** cria uma execução `waiting_codex` e um pedido limitado a 20 demandas/12 mil caracteres. Leia o pedido na central antes de enviá-lo: ele contém os detalhes das demandas. O Codex CLI está instalado nesta máquina e oferece `codex exec`, `--sandbox read-only` e `--output-schema` ([documentação oficial](https://developers.openai.com/cookbook/examples/codex/build_code_review_with_codex_sdk)). O Auton **não inicia o Codex nem acessa sua autenticação**.

Para um ensaio manual apenas com demandas fictícias, copie o pedido no painel. Em PowerShell na pasta do projeto:

```powershell
New-Item -ItemType Directory -Force .auton\codex_stage | Out-Null
Get-Clipboard | Set-Content -Encoding utf8 .auton\codex_stage\prompt.txt
$schema = (Resolve-Path .\auton\schemas\curation.schema.json).Path
$stage = (Resolve-Path .\.auton\codex_stage).Path
Get-Content -Raw .auton\codex_stage\prompt.txt | codex exec --ignore-user-config --no-subagents --ephemeral --sandbox read-only -C $stage --output-schema $schema --output-last-message "$stage\result.json" -
```

O comando usa o login/limites que a CLI solicitar ou já possuir e pode enviar o pedido ao provedor. **Não o execute com dados pessoais enquanto o isolamento de leitura do Codex nesta máquina não for validado.** O modo `read-only` limita escrita; não é prova de que arquivos pessoais sejam ilegíveis. Depois, abra `result.json`, revise e cole o JSON em **Importar JSON** na execução correspondente. O Auton valida IDs de todas as demandas e campos obrigatórios, registra a origem como `manual_import_unverified` e passa o guia ao construtor interno. Não executa comandos contidos no JSON.

## Dados e backup

`GET /api/export` devolve JSON das tabelas com o token no cabeçalho `x-auton-token`. O botão **Criar backup** faz uma cópia consistente do SQLite em `.auton/backups/` e verifica sua integridade. Projetos, entregas e versões de skills estão no banco; o token fica fora da cópia. Não versione `.auton/` nem dados pessoais.

Para restaurar, **pare o servidor**. Em um terminal na pasta do projeto, substitua `<arquivo>` pelo nome mostrado no painel:

```powershell
.\.venv\Scripts\python -c "from auton import backup; print(backup.restore_to('.auton/backups/<arquivo>', '.auton/restaurado.db'))"
Move-Item .auton\auton.db .auton\auton.anterior.db
Move-Item .auton\restaurado.db .auton\auton.db
```

O primeiro comando recusa substituir arquivos existentes e verifica a cópia. A restauração foi testada em arquivo novo; a troca manual do banco ativo deve ser feita com o servidor parado. Preserve `auton.anterior.db` até conferir os dados.

## Limites atuais

- A conversa guarda histórico e dá orientação, mas não interpreta intenções nem executa comandos.
- A avaliação é textual e básica; a aprovação significa apenas revisão do exercício. A rubrica pode ser enganada e não substitui revisão humana.
- A skill permanece **candidata**. Não há promoção automática, reutilização comprovada nem fine-tuning.
- O ensaio de reutilização verifica apenas texto em um segundo cenário fictício. A versão, origem, critérios e resultado ficam no banco; isso ainda não prova utilidade em trabalho real.
- Sem sandbox de sistema, código gerado, shell, navegação e integrações externas ficam bloqueados. Um `venv` não isola o host.
- A autenticação por token protege a API local; não há acesso remoto, múltiplos usuários ou TLS.
- O worker funciona enquanto o processo da aplicação está aberto; serviço automático do Windows ainda não foi configurado.
- A inferência lenta ocorre fora da transação de escrita; cancelamento descarta o resultado tardio. Há apenas um worker e ainda falta controle de concorrência para várias instâncias.
- A aplicação não chama ChatGPT/Codex. Uma integração futura precisa usar um mecanismo oficialmente suportado e autorizado; [ChatGPT e API têm faturamento separado](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform). Nenhuma credencial ou gasto foi ativado.
- A linha de produção ainda não tem modelo forte conectado nem construtor de software isolado. O guia e a amostra são documentos internos; a qualidade comercial exige pesquisa e validação posteriores.
- A ponte Codex é manual. A integração automática exigirá isolamento de leitura comprovado, limites de uso, autorização de conta e testes de custo/qualidade; nenhum deles está ativado pelo botão de preparo.

Veja [arquitetura](docs/architecture.md), [segurança](docs/security.md), [roteiro](docs/roadmap.md) e [diário](docs/progress.md).
