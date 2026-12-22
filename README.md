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

A central abre em **Visão geral**, com conexão, decisões pendentes e próximo passo. **Conversa** reúne login e diálogos; **Aprovações** separa revisão de risco, simulação e uso do plano; **Treinamento** contém objetivos, produção interna e exercícios; **Histórico e dados** reúne evidências e backup. Revisão de risco apenas registra a decisão: o objetivo continua bloqueado. Para uma entrega interna, leia a amostra na aba Treinamento antes de decidir. A página atualiza a cada 5 segundos quando você não está editando um campo.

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

## Conversa e aprovação na central

Na seção **Conversa e aprovação**, crie uma conversa opcionalmente vinculada a um objetivo e envie uma tarefa interna de treinamento. O Auton registra uma proposta, a rota desejada, o provedor realmente usado e uma estimativa de tamanho da entrada. Aprove, rejeite ou cancele na própria central. Após aprovação, o worker retoma o trabalho e guarda o resultado; após reinício, retoma apenas turnos locais aprovados e idempotentes. O histórico fica no banco e na exportação.

Sem login, tarefas simples usam regra local; tarefas médias/difíceis usam um provedor fake explicitamente marcado. Para usar o plano ChatGPT, clique **Conectar ChatGPT** na aba Conversa, conclua o consentimento oficial no navegador, volte e clique **Carregar modelos**. Selecione uma tarefa média/difícil, modo **Usar plano ChatGPT** e um modelo do catálogo. Leia a proposta na aba Aprovações e clique **Autorizar esta chamada** para iniciar a inferência textual. A disponibilidade depende da elegibilidade da conta e do modelo. Nenhuma resposta fake atesta qualidade real.

Após **um novo login explícito**, o Auton guarda access, refresh e ID tokens em `.auton/siwc_session.dpapi`, cifrados pela DPAPI da conta Windows atual; o arquivo não entra no Git, no banco nem no backup. A sessão é restaurada ao iniciar e o refresh token é trocado atomicamente quando necessário. A versão anterior guardava apenas em memória, portanto você terá de conectar **uma vez** após atualizar. A central indica se a sessão está salva e avisa quando expirou ou não pode ser lida. **Desconectar ChatGPT** apaga a cópia local e solicita revogação remota; se a rede falhar, a central avisa que a revogação não foi confirmada. Não copie esse arquivo para outro usuário ou máquina esperando que ele funcione: a DPAPI está vinculada à conta Windows. Use um só processo do servidor; a rotação é serializada dentro desse processo. A opção de gerenciar acesso e uso fica nas [configurações do ChatGPT](https://chatgpt.com/#settings/usage). Risco alto é bloqueado. Cancelamento durante inferência descarta o resultado, mas a requisição já iniciada pode consumir o plano até terminar ou atingir o timeout. A estimativa de tokens antes da resposta não é consumo medido. Não há botão de copiar/colar pedidos para outro chat.

## Avaliação de rotas

A seção **Avaliação de rotas** tem três casos fictícios com critérios gravados antes da execução: escopo simples, relato ambíguo e contato externo de risco alto. A regra é avaliada primeiro. Se passar, não chama LLM. Se falhar no relato ambíguo, a central pode criar **uma proposta** para um modelo Plus do catálogo; a chamada só ocorre após aprovação individual e não há repetição automática. Se o mesmo modelo já falhou nas checagens ou recebeu revisão humana negativa nesse caso, o roteador pede replanejamento em vez de repetir a chamada. O caso de risco alto é bloqueado sem chamada. Cada execução guarda checagens, rota desejada/usada e, quando houver resposta completa, tokens e latência reportados. Falha ou entrada alterada aparece destacada. A checagem automática mede formato e afirmações proibidas conhecidas; **qualidade útil exige revisão humana**. Não há promoção de skill nem ação externa.

Um ensaio real autorizado foi feito em 21/12/2026 com `gpt-6.1-sol`: uma resposta concluída, 400 tokens de entrada, 220 de saída e 5.952 ms. A estrutura passou na rubrica, mas alguns acentos do enunciado foram substituídos pelo terminal de teste. O histórico marca `observed_input_loss` e **não usa esse ensaio para comparar modelos**. A sessão foi reiniciada depois para carregar a nova central; será necessário novo login para futuros testes reais.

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

A integração ocorre **dentro da central**. O caminho oficial e os limites estão em [Integração com ChatGPT Plus](docs/integracao-chatgpt.md). O fluxo antigo de copiar e importar respostas foi retirado.

- A conversa registra proposta e decisão. Sem login, produz apenas resultado simulado; com conta elegível, pode solicitar plano textual a um modelo real após aprovação. Não executa comandos. A conversa antiga permanece apenas como histórico legado.
- A avaliação é textual e básica; a aprovação significa apenas revisão do exercício. A rubrica pode ser enganada e não substitui revisão humana.
- A skill permanece **candidata**. Não há promoção automática, reutilização comprovada nem fine-tuning.
- O ensaio de reutilização verifica apenas texto em um segundo cenário fictício. A versão, origem, critérios e resultado ficam no banco; isso ainda não prova utilidade em trabalho real.
- Sem sandbox de sistema, execução de código gerado, shell e navegação por agente ficam bloqueados. A integração textual OAuth não oferece ferramentas ao modelo. Um `venv` não isola o host.
- A autenticação por token protege a API local; não há acesso remoto, múltiplos usuários ou TLS.
- O worker funciona enquanto o processo da aplicação está aberto; serviço automático do Windows ainda não foi configurado.
- A inferência lenta ocorre fora da transação de escrita; cancelamento descarta o resultado tardio. Há apenas um worker e ainda falta controle de concorrência para várias instâncias.
- A integração oficial [Sign in with ChatGPT](https://developers.openai.com/siwc/token-sharing-open-source) foi autenticada pelo proprietário e exercitada uma vez com uma conta real. Usa somente Responses API com `store=false`, `stream=true`, sem ferramentas. Os limites do plano são compartilhados com outros apps. Isso não acessa a sessão desta conversa nem ativa faturamento de API por chave. Reinício do servidor apaga a sessão OAuth em memória.
- A linha de produção ainda não tem modelo forte conectado nem construtor de software isolado. O guia e a amostra são documentos internos; a qualidade comercial exige pesquisa e validação posteriores.

Veja [arquitetura](docs/architecture.md), [segurança](docs/security.md), [roteiro](docs/roadmap.md) e [diário](docs/progress.md).

## Ensaio de passagem de contexto

Em **Treinamento → Ensaio de passagem de contexto**, use a simulação ou teste o executor Qwen com plano sintético. Para o fluxo Plus → Qwen, conecte e carregue o catálogo em **Conversa**, escolha o planejador no ensaio e proponha. Autorize somente o turno desejado em **Aprovações**. O histórico mostra as duas variantes, tokens reportados e limites da comparação. O Qwen deve estar disponível em 127.0.0.1:11434. A comparação é experimental e a qualidade estrutural não substitui revisão humana.

## Aprovações de treinamento

Treinos internos simples com resultado determinístico verificado podem concluir automaticamente sem criar habilidades. Em **Treinamento**, desmarque a preferência para voltar ao modo manual. Revisões antigas de exercícios fictícios ficam em **Aprovações → Revisões opcionais de treino**. Risco, uso Plus e ações sensíveis continuam exigindo decisão específica.

O ensaio real de 22/12 teve falha de escopo na saída local completa. As contagens e tentativas constam no diário; a economia de qualidade equivalente permanece não comprovada.
