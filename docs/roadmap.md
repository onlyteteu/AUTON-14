# Próximos passos

0. A versão nova restaura sessão OAuth cifrada após reinício. O servidor antigo ainda está conectado em memória e foi preservado; na próxima troca de versão, será necessária uma última reconexão para criar o arquivo DPAPI. Depois repetir o exercício ambíguo **pela interface da central** para medir um enunciado UTF-8 intacto. Comparar com baseline e revisão humana, sem chamar Plus automaticamente mais de uma vez por execução. Acumular casos independentes para decidir rotas e modelos por qualidade e uso reportado. Para o construtor Codex com ferramentas, exigir isolamento de leitura/execução antes da ativação.

1. Melhorar avaliação com casos adversos e revisão de qualidade; medir falhas por tipo de tarefa e modelo.
   - Já existem quatro casos e uma rubrica textual; próximo passo é usar julgamentos humanos e exemplos adversos mais variados.
2. Separar worker do servidor, acrescentar lease, limites de tentativa e registro de exceções.
3. Adicionar testes de skill candidata com novos exemplos e promoção/rollback manual.
4. Implementar sandbox de sistema para código não confiável após decisão sobre Docker/WSL; até lá manter bloqueado.
5. Ampliar conversa com interpretação de intenção e confirmação explícita de execução.
6. Integrar pesquisa pública somente após política de fontes, consentimento e verificação de evidências.
7. Criar serviço de inicialização local e backup automatizado com testes de restauração.
8. Validar qualidade e latência de briefings do modelo local com casos pequenos; avaliar alternativa mais rápida antes de habilitar por padrão. A chamada já ocorre fora da transação de escrita, mas não há interrupção física da inferência em curso.
10. Adicionar lease por objetivo para múltiplos workers, medição de qualidade por tipo de tarefa e limites de tempo rígidos por tarefa antes de ativar provedores externos.
11. Conectar um modelo capaz ao curador/planejador por gateway autorizado, validar cada demanda com fontes e testar a qualidade do guia contra o baseline. Conectar um executor mais econômico somente após sandbox de sistema e testes de artefatos. Manter provedor, custo e revisão visíveis.
9. Criar avaliação mais forte de skills com dados independentes, revisão humana de cada versão e rollback; hoje só existe ensaio textual simulado.
