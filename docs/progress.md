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

## 21/12/2026 — terceira etapa

- Ensaio único controlado com `qwen3:4b-instruct` instalado: 72,67 s totais, sendo 41,28 s de carga, 25,18 s de processamento do prompt e 6,17 s de geração de 13 tokens. Respondeu ao pedido curto. Não foi medido um briefing completo nem uma segunda inferência quente.
- Rota local permanece desligada por padrão. Habilitação requer `AUTON_ENABLE_LOCAL_MODEL=1` e nome do modelo. Prompt encurtado, saída limitada a 64 tokens e timeout de rede elevado para 100 s; circuit breaker mantido.
- Fluxo simulado agora cria projeto, entrega interna e feedback persistidos. Aprovação continua apenas revisão humana do exercício.
- `python -m unittest discover -s tests -v`: 10 testes passaram.
- API real em `127.0.0.1:8765`: objetivo de teste #2 chegou a projeto e entrega internos; decisão de **teste** com feedback resultou em `completed`, 1 projeto, 1 entrega e 1 feedback. Essa decisão automatizada de verificação não representa aprovação pessoal de Matheus.

## 21/12/2026 — quarta etapa

- Habilidades candidatas agora têm versão, origem, pré-condições, critérios e procedimento persistidos. Versões antigas recebem metadados iniciais na migração.
- Ensaio de reutilização aceita outro caso fictício, rejeita o mesmo título de origem, guarda saída e avaliação e nunca altera o status `candidate`.
- Backup consistente do SQLite com verificação de integridade, API e botão no painel. Restauração em arquivo novo testada; troca do banco ativo permanece manual, com servidor parado.
- `python -m unittest discover -s tests -v`: 11 testes passaram. A primeira tentativa falhou por conexão SQLite mantida aberta pelo próprio teste no Windows; corrigida antes da execução final.
- API real após migração: `GET /` 200; skill antiga recebeu versão inicial, ensaio em segundo caso passou e ficou registrado; `POST /api/backup` gerou arquivo verificado em `.auton/backups/`. O painel contém controles de ensaio e backup.

## 21/12/2026 — revisão de segurança e roteamento

- Revisadas rotas da API e operações de arquivo/processo. Removida configuração de dados fora do projeto; restauração restrita a `.auton`; middleware verifica endereço real do cliente além do Host. `.auton` e `.venv` continuam ignorados pelo Git.
- Cada objetivo guarda tipo, papel lógico escolhido, complexidade, risco, limite local de tokens e resumo curto de contexto. O roteador não usa mais o tamanho do título como dificuldade. Papéis lógicos aparecem nos eventos, sem processos agentes adicionais.
- Modelo é chamado fora da transação SQLite. Cancelamento durante a chamada descarta o resultado. Risco alto para antes da produção; qualidade estruturada e tarefas simples evitam LLM. Timeout exibe contagens de tokens como desconhecidas.
- `python -m unittest discover -s tests -q`: 17 testes passaram antes da última verificação de caminhos; execução final registrada abaixo. Cobrem bloqueio de cliente remoto, API sem token, caminhos privados, restauração fora do projeto, política explícita, risco alto, cancelamento durante inferência, contagem desconhecida após timeout e fluxo simulado.
- Smoke HTTP real em `127.0.0.1:8765`: API sem token retornou 401; objetivo curto classificado explicitamente como revisão estruturada difícil usou procedimento determinístico; objetivo de risco alto parou em `waiting_approval` sem chamada ao modelo. A primeira leitura ocorreu antes de o worker concluir o segundo objetivo; a verificação posterior confirmou a parada.
- `git check-ignore` confirmou `.auton/auton.db`, `.auton/token` e `.venv/Scripts/python.exe` fora do versionamento.
- Após reinício, smoke HTTP confirmou página 200, papel `avaliador` migrado para objetivo de revisão estruturada e política visível no HTML.
- Última revisão de caminhos bloqueou também redirecionamento por links de banco, token e pasta de backups; testes finais abaixo.
- Execução final após essa revisão: 17 testes passaram em 0,821 s (`.venv\\Scripts\\python -m unittest discover -s tests -q`).

## 21/12/2026 — linha de produção interna

- Criado inbox de demandas com origem declarada e execução persistente de coletor, curador, planejador, construtor e avaliador. Pontuação por completude é explicitamente baseline, não evidência de mercado.
- Passagens registram classe solicitada e provedor real. Guia e amostra internos ficam disponíveis para revisão; o construtor usa os passos do guia recebido.
- Nenhum modelo forte está conectado. Não houve pesquisa pública, contato externo ou execução de código gerado.
- `python -m unittest discover -s tests -q`: 19 testes passaram em 1,044 s.
- Smoke HTTP real em `127.0.0.1:8765`: duas demandas fictícias inseridas; execução #1 chegou a `waiting_review`, selecionou a demanda #2, gravou guia e amostra e registrou cinco passagens de papel. A revisão ficou pendente para Matheus. Nenhum modelo externo foi chamado.

## 21/12/2026 — correção do plano de integração

- Matheus rejeitou o transporte manual de pedidos e respostas para outro chat. A ponte `codex_manual` foi retirada do código, API, painel e instruções. O banco existente não foi apagado: a execução antiga que esperava importação foi marcada `paused_unsupported`; o histórico legado continua incluído na exportação JSON.
- Verificadas as documentações oficiais de Sign in with ChatGPT, Codex app-server e Codex SDK. O fluxo alvo é autenticação autorizada e trabalho dentro da central. Elegibilidade real da conta e isolamento do Codex com ferramentas ainda não foram verificados; não houve login, leitura de token ChatGPT ou chamada ao provedor. Ver `docs/integracao-chatgpt.md`.
- `.venv\Scripts\python -m unittest discover -s tests -q`: **20 testes passaram** em 0,985 s, incluindo preservação e pausa de execução legada.
- Servidor reiniciado somente em `127.0.0.1:8765`. Smoke HTTP real: página 200, botão manual ausente, 2 execuções no banco (1 legada pausada), API sem token 401. Nenhuma execução externa foi iniciada.

## 21/12/2026 — conversa aprovada dentro da central

- Criadas conversas vinculáveis a objetivos e turnos persistentes em SQLite. Cada turno guarda mensagem, complexidade, risco, rota desejada e usada, motivo, proposta, decisão, resultado e estimativa aproximada de tamanho da entrada.
- `TextProvider` separa planejamento e conclusão. Regra local atende pedidos simples; provedor fake explicitamente rotulado exercita pedidos médios/difíceis. O modo real e risco alto são bloqueados. Nenhuma chamada ChatGPT, login, leitura de credenciais, ferramenta externa ou execução de código gerado ocorreu.
- A central permite enviar mensagem, aprovar/rejeitar/cancelar proposta e acompanhar o resultado após o worker retomar. Turno local interrompido pode ser retomado após reinício. Histórico incluído na exportação.
- `.venv\Scripts\python -m unittest discover -s tests -q`: **23 testes passaram** na execução final em 1,211 s. Novos testes cobrem vínculo com objetivo, rota desejada versus real, autenticação, bloqueio de modo real/risco alto, rejeição, cancelamento, aprovação, conclusão e recuperação.
- `node` analisou o script da central: `JS OK`. Smoke HTTP em `127.0.0.1:8765`: página 200 e seção de conversa presente; mensagem simulada criou proposta `waiting_approval`, decisão mudou para `approved`, worker concluiu como `fake_capable`; endpoint sem token retornou 401. Nenhum provedor real foi usado.
- Após a limpeza da rota antiga `/api/messages`, servidor reiniciado em loopback: página 200, status `chatgpt=disconnected` e `live_available=false`, 1 turno simulado persistido e rota antiga retornando 404.

## 21/12/2026 — conector Sign in with ChatGPT preparado

- Implementado fluxo OAuth oficial para projeto pessoal local: URL de consentimento gerada somente após clique autenticado, callback em `127.0.0.1:8765`, PKCE, `state`, nonce, verificação de ID token por JWKS, emissor, audiência, conta e escopos. Acesso OAuth permanece somente em memória; `.auton/` guarda apenas identificadores de host, cliente e conta, fora do Git. Não houve login real nem leitura da sessão Codex existente.
- Após conexão autorizada, a central pode buscar o catálogo de modelos por clique. Um turno real de complexidade média/alta exige modelo desse catálogo e aprovação individual antes de chamar Responses API com `store=false`, `stream=true` e sem ferramentas. Resultado só é aceito após `response.completed`; uso reportado e latência ficam no turno. Limite de texto e timeout locais; nenhum `max_output_tokens` foi enviado porque o fluxo oficial preview não o aceita.
- Turno real interrompido por reinício não é repetido automaticamente. Cancelamento durante chamada descarta resposta tardia, mas não garante interrupção imediata do consumo remoto. Sessão em memória expira e precisa de novo login; não há refresh nem revogação remota nesta etapa. A escolha de modelo real é manual no catálogo; roteamento econômico automático entre modelos Plus ainda não foi validado.
- Dependência `PyJWT[crypto]` instalada somente em `.venv` e fixada em `requirements.txt`. `.venv\Scripts\python -m unittest discover -s tests -q`: **27 testes passaram** na execução final em 1,679 s. Testes de OAuth/SSE usaram HTTP e assinaturas falsos, sem conta ou rede de inferência. `node` verificou sintaxe do script da central (`JS OK`).
- Smoke HTTP após reinício em loopback, **sem acionar login**: página 200 e controle de conexão presente; status `live_available=false`, `credentials_persisted=false`; modelos sem token local retornaram 401 e modelos com token local, mas sem sessão ChatGPT, retornaram 503; callback com `state` inválido retornou 400. Elegibilidade e chamada real continuam não verificadas.

## 21/12/2026 — avaliador e primeiro ensaio Plus autorizado

- Criados três exercícios fictícios persistentes em `benchmark_runs`, com critérios definidos antes da execução: escopo simples, curadoria de relato ambíguo e contato externo de risco alto. O roteador testa regra primeiro; sucesso evita LLM, falha no relato ambíguo pode criar uma proposta Plus de **uma tentativa**; risco alto bloqueia. Histórico de falha nas checagens ou revisão humana negativa impede repetir o mesmo modelo nesse caso sem replanejamento. Nenhuma seleção econômica entre modelos Plus foi alegada, pois ainda não há amostra suficiente.
- Matheus havia conectado o Plus pela central e autorizou **um** ensaio real. O catálogo da sessão listou `gpt-6.1-sol`; foi criada apenas a proposta nova do caso fictício, turno #2, e somente ela foi aprovada. Não foram aprovadas revisões antigas. A chamada concluiu: 400 tokens de entrada, 220 de saída, 5.952 ms; uma única resposta de 978 caracteres. A rubrica determinística marcou 8/8 checagens estruturais verdadeiras. Isso **não** comprova qualidade comercial, factualidade externa ou margem; revisão humana permanece pendente.
- O enunciado foi enviado do terminal de teste e 10 caracteres acentuados viraram `U+FFFD` no transporte, embora o comprimento fosse preservado. A observação foi vinculada ao turno real como `observed_input_loss` e não entra como comparação válida entre modelos. O próximo ensaio, se autorizado, deve partir da central para manter UTF-8 intacto. Nenhuma segunda chamada real foi feita.
- Casos internos no banco: `simple_scope` passou por `rules` sem LLM; `high_risk` ficou `blocked` por política sem LLM. Revisões de objetivos anteriores continuaram pendentes (3 ao fim do smoke); nenhuma foi decidida por este trabalho.
- `.venv\Scripts\python -m unittest discover -s tests -q`: **31 testes passaram** na execução final em 1,286 s. Cobrem rota econômica, bloqueio, avaliação de JSON/alegações proibidas, escalonamento após falha, parada por falha histórica do mesmo modelo, revisão humana sem duplicação e registro de entrada alterada. `node` verificou sintaxe da UI: `JS OK`.
- Servidor reiniciado somente em `127.0.0.1:8765` para carregar a central nova, encerrando a sessão OAuth em memória. Smoke HTTP: página 200 com seção de avaliação, 3 casos, 3 execuções persistidas, turno real #2 `completed`, API sem token 401, Plus desconectado como esperado. É necessário novo login para outro ensaio real.

## 21/12/2026 — persistência protegida e central mais legível

- Adicionado armazenamento OAuth cifrado por Windows DPAPI dentro de `.auton/siwc_session.dpapi`, vinculado à conta Windows atual. Novo login salva access, refresh e ID tokens fora do banco, backup, Git, logs e interface. O servidor restaura a sessão ao iniciar e renova tokens sob lock, gravando a rotação por substituição atômica. Falha temporária preserva a credencial com espera de 60 s; erro terminal de autorização remove a cópia local. Desconectar apaga a cópia local e solicita revogação remota, informando quando esta não foi confirmada. A sessão antiga em memória não pode ser migrada sem o refresh token original; será preciso conectar uma vez após carregar a versão nova.
- A central agora abre em visão geral com conexão, contagem de pendências e próximo passo. Navegação separa Conversa, Aprovações, Treinamento e Histórico/dados. A fila descreve o efeito da revisão de risco, da simulação e da chamada Plus; a revisão de risco continua bloqueada. Backup e token local foram para Histórico/dados. A atualização ocorre a cada 5 s fora de campos em edição.
- `.venv\Scripts\python -m unittest discover -s tests -q`: **35 testes passaram** em 1,517 s. Cobrem restauração simulada, rotação de refresh token, ciphertext sem token legível, arquivo corrompido/expirado, falha temporária, autorização revogada, desconexão, autenticação da API e presença da navegação. HTTP/OAuth dos testes são falsos; nenhum login ou chamada Plus foi feito nesta atualização. `node --check` passou para o script da central; `git diff --check` passou; `.auton/siwc_session.dpapi` foi confirmado ignorado pelo Git.
- Smoke HTTP de leitura do servidor **antigo** em `127.0.0.1:8765`: UI 200 e status Plus `connected`, `credentials_persisted=false`. Como havia uma conexão ativa, o servidor não foi reiniciado. A versão nova foi verificada via `TestClient` isolado; ela aparecerá quando o processo principal for reiniciado. Esse reinício encerrará a sessão antiga e exigirá um único novo consentimento para criar a credencial persistente. Nenhuma aprovação pendente foi alterada.
# Revisão visual da central

- Edge com Playwright em servidor isolado na porta 8766, com banco de teste. Capturas de cinco abas em 1440×900 e 390×844 mostraram navegação funcional e nenhuma rolagem horizontal da página. A navegação móvel cortava abas e o contador exibia plural incorreto. Corrigidos ambos e o espaçamento dos formulários móveis.
- As capturas cobriram estado desconectado e fila vazia. Nenhum login, inferência ou aprovação foi acionado. 35 testes passaram. O servidor principal permaneceu intacto.

## Verificação final da sessão e central

Servidor iniciado em 127.0.0.1:8765 conforme README. HTTP 200, status disconnected, live_available=false, credentials_persisted=false, authentication_started=false. Sem login, inferência ou decisões. Não houve sessão real para testar catálogo ou reinício autenticado.

DPAPI real validada entre dois processos distintos com credenciais sintéticas em diretório temporário dentro do projeto. Restauração e flags de persistência passaram. 11 testes de SIWC/API passaram. A central oferece Conversa → Conectar ChatGPT; o consentimento real permanece a cargo do usuário.

## Ensaio de passagem Plus → Qwen

A linha anterior usava apenas regras em todos os papéis. Foi criado um ensaio separado em Treinamento. Após conectar e carregar o catálogo em Conversa, selecione o planejador e proponha o ensaio. Autorize o turno específico em Aprovações. O worker valida referências e incerteza do plano concluído e chama o Qwen local com contexto completo e compacto. Cada cenário inclui o custo em tokens do mesmo plano; o total efetivo conta o plano uma vez. A execução não gera código nem ferramentas. Se o plano falhar, não há repetição automática. O Qwen precisa estar disponível em localhost. Resultados estruturais exigem revisão humana.

Ensaio real local com plano sintético: contexto completo 193 entrada + 60 saída = 253 tokens, compacto 89 + 60 = 149. Total efetivo 402 tokens, redução observada de 41,1% no cenário compacto. Ambos passaram na checagem estrutural. Latências 937 ms e 16.312 ms. Uma única amostra não comprova ganho geral nem qualidade comercial. Nenhuma chamada Plus foi feita. O teste Plus → Qwen usa provedores simulados.

40 testes passaram. Smoke isolado confirmou API autenticada, UI HTTP 200 e persistência do ensaio simulado. Plus desconectado, sem turnos ou produção em andamento na verificação.

Revisão final do ensaio — removido o planejador local que recebia a resposta pronta. Validador único rejeita referências malformadas, passos inválidos e ausência de incerteza sobre preço e comprador. Falhas de JSON preservam contagens reportadas pelo Ollama. Testes usam agent.decide e agent.tick com inferência falsa e verificam cancelamento. HTTP 200 na central em 8765 confirmou seletor, botão, vínculo ao catálogo e rota autenticada. O ensaio real Plus permanece pendente de autorização. As medidas locais anteriores foram feitas antes do endurecimento da rubrica; não foram repetidas.

## Revisão do avaliador Plus → Qwen

A rubrica textual verifica referências, 12 fichas, revisão interna, escopo e ausência de preço ou comprador validados. Aceita as formulações “não há preço nem comprador validado” e “preço e comprador não validados”. Rejeita contradições explícitas conhecidas. É uma checagem conservadora deste cenário, sujeita a falsos positivos e negativos. A utilidade continua exigindo revisão humana.

A central atualiza o histórico ao abrir Treinamento e a cada 10 segundos nessa aba. Mostra motivos por critério, contagens disponíveis inclusive de tentativas inválidas e separação entre tokens locais e Plus. A economia só é calculada quando as duas saídas passam e as contagens estão completas.

43 testes passaram. JavaScript validado com node --check. HTTP 200 em 8765 confirmou a interface atualizada. Status sanitizado após reinício mostrou Plus desconectado, sem sessão persistida nem login iniciado. Nenhuma aprovação ou inferência Plus foi acionada. Nenhum novo ensaio local foi necessário.

## Comparativo real autorizado e revisão de treino

Em 22/12, o planejador GPT-6-Luna usou 187 tokens de entrada e 173 de saída, 4.015 ms. O controle Plus com plano e notas usou 233 + 147 tokens, 4.217 ms. Ambos são turnos aprovados especificamente por Matheus nesta conversa. Nenhuma outra chamada Plus foi feita.

Qwen com saída original atingiu o teto de 64 tokens nas duas variantes. Completo 216 + 64, 3.953 ms; compacto 112 + 64, 921 ms. JSON truncado. Na tentativa local com ações curtas, completo 230 + 43, 781 ms; compacto 126 + 35, 500 ms. A saída completa acrescentou “Validar preço do produto”, fora do escopo. A compacta e o controle preservaram fatos na rubrica, mas produziram instruções genéricas, sem comprovar utilidade da entrega. Não há economia validada entre entregas equivalentes.

Total efetivo do experimento 740 tokens Plus e 890 locais, somando 1.630. O plano foi contado uma vez. Para cenários hipotéticos sem tentativas anteriores, controle com plano 740 tokens Plus, compacto com plano 360 Plus + 161 locais. Essas contagens não estabelecem qualidade equivalente nem cobrança monetária.

A política de treino automático só conclui objetivos de risco e complexidade baixos com saída determinística exatamente correspondente ao briefing simulado e uso sem falha. Não cria habilidade ou aprovação humana. A preferência reversível fica em Treinamento. Revisões antigas de exercícios e amostras fictícias ficam opcionais, preservadas; risco e uso Plus continuam na fila principal.

Após reinício controlado, a sessão Plus persistida foi recuperada. Smoke Edge confirmou duas revisões opcionais e uma decisão principal, preferência ativa e histórico visível. 44 testes passaram. Nenhuma pendência antiga foi decidida.
