# Arquitetura inicial

`auton/api.py` expõe a central local e inicia um worker. `engine.py` avança uma transição persistida por ciclo. `storage.py` guarda estado e eventos no SQLite. `policy.py` contém a lista fechada de ferramentas. `models.py` decide a rota e encapsula Ollama; a interface de retorno pode ser substituída por outro provedor. `console/index.html` consulta a API e mostra estados reais do banco.

O fluxo é `queued → opportunity → plan → draft → evaluate → deliver → approval → done`. O projeto e a entrega são internos e simulados. A revisão registra feedback, cria memória e skill candidata quando aprovada, nunca uma skill ativa. Cada etapa usa uma transação; após reinício, o worker lê a fase salva. O custo monetário de inferência local é registrado como zero; tempo e tokens são separados.

## Decisões

1. SQLite antes de PostgreSQL: uma instância pessoal, backup simples e menor custo operacional.
2. Worker embutido antes de LangGraph/Temporal: transições pequenas e explícitas permitem verificar política e retomada. Separar o worker quando houver fila concorrente real.
3. UI em HTML/JS sem build: mantém a central executável com menos dependências. Um frontend TypeScript pode entrar quando a interação crescer.
4. Roteador fixo e auditável: `goal_policies` armazena tipo, papel lógico, complexidade, risco e orçamento escolhido para cada objetivo. Hipótese usa papel executor; revisão estruturada usa papel avaliador. Tarefa simples ou revisão estruturada usa procedimento determinístico; hipótese mais complexa usa Ollama só após habilitação explícita e sem falha local recente; risco alto interrompe antes da produção. Limites: resumo de até 200 caracteres entregue do pesquisador simulado ao papel escolhido, até 64 tokens de saída e timeout de rede de 100 segundos. Após falha, espera três execuções determinísticas bem-sucedidas. Tentativa local e fallback são linhas separadas no uso; contagens desconhecidas ficam sinalizadas.
7. O estado `model_pending` permite chamada longa fora da transação de escrita. O resultado só é gravado se o objetivo ainda estiver ativo; cancelamento durante a chamada descarta a resposta. Uma única instância de worker é pressuposta nesta versão.
8. `production.py` mantém uma linha de produção separada para demandas inseridas na central. `role_handoffs` registra o contrato entre coletor, curador, planejador, construtor e avaliador. `requested_class` distingue a classe desejada do `actual_provider` usado. A versão inicial usa apenas baseline determinístico. O construtor incorpora passos do guia na amostra; nenhuma etapa executa código.
9. `codex_bridge.py` prepara um pedido de curadoria para todas as demandas da execução, com schema JSON. Em modo `codex_manual`, a execução espera importação; não chama a CLI. A importação valida análises para todos os IDs e guia/critério/lacunas antes de entregar texto ao construtor. Origem do JSON importado não é verificável, portanto `actual_provider=manual_import_unverified`.
5. Casos de treinamento têm rubricas textuais persistidas em `exercise_evaluations`. A comparação mede somente o texto produzido no exercício simulado; não atesta demanda ou comportamento no mundo.
6. Habilidades aprovadas no exercício geram uma versão `0.1` em `skill_versions`, sempre com status `candidate`. `skill_runs` guarda ensaios em casos fictícios diferentes da origem; não ativa a skill. Backup usa a API de backup do SQLite e verifica `PRAGMA integrity_check`.

Referências oficiais consultadas: [FastAPI, execução manual](https://fastapi.tiangolo.com/deployment/manually/) e [API local do Ollama](https://docs.ollama.com/api/introduction).
