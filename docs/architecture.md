# Arquitetura inicial

`auton/api.py` expõe a central local e inicia um worker. `engine.py` avança uma transição persistida por ciclo. `storage.py` guarda estado e eventos no SQLite. `policy.py` contém a lista fechada de ferramentas. `models.py` decide a rota e encapsula Ollama; a interface de retorno pode ser substituída por outro provedor. `console/index.html` consulta a API e mostra estados reais do banco.

O fluxo é `queued → opportunity → plan → draft → evaluate → deliver → approval → done`. O projeto e a entrega são internos e simulados. A revisão registra feedback, cria memória e skill candidata quando aprovada, nunca uma skill ativa. Cada etapa usa uma transação; após reinício, o worker lê a fase salva. O custo monetário de inferência local é registrado como zero; tempo e tokens são separados.

## Decisões

1. SQLite antes de PostgreSQL: uma instância pessoal, backup simples e menor custo operacional.
2. Worker embutido antes de LangGraph/Temporal: transições pequenas e explícitas permitem verificar política e retomada. Separar o worker quando houver fila concorrente real.
3. UI em HTML/JS sem build: mantém a central executável com menos dependências. Um frontend TypeScript pode entrar quando a interação crescer.
4. Roteador fixo e auditável: tarefa simples usa procedimento determinístico; tarefa mais difícil usa Ollama só após habilitação explícita e se não houver falha local recente; risco alto bloqueia. Limites: 200 caracteres de objetivo no contexto, 64 tokens de saída e timeout de rede de 100 segundos. Após falha, espera três execuções determinísticas bem-sucedidas. Uma tentativa local falha e um fallback são linhas separadas no uso. Não há API paga ou escalada para nuvem.
5. Casos de treinamento têm rubricas textuais persistidas em `exercise_evaluations`. A comparação mede somente o texto produzido no exercício simulado; não atesta demanda ou comportamento no mundo.
6. Habilidades aprovadas no exercício geram uma versão `0.1` em `skill_versions`, sempre com status `candidate`. `skill_runs` guarda ensaios em casos fictícios diferentes da origem; não ativa a skill. Backup usa a API de backup do SQLite e verifica `PRAGMA integrity_check`.

Referências oficiais consultadas: [FastAPI, execução manual](https://fastapi.tiangolo.com/deployment/manually/) e [API local do Ollama](https://docs.ollama.com/api/introduction).
