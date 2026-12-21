# Segurança

Na conversa nova, somente `rules` e `fake_capable` são provedores executáveis; ambos produzem texto local fixo e não recebem ferramentas de arquivo, shell ou rede. A rota `chatgpt_plus` é apenas intenção registrada quando o pedido é complexo; `mode=live` retorna erro enquanto não houver autenticação e adaptador revisados. Aprovação na central só libera produção de texto simulado.

- Bind em `127.0.0.1`; middleware também rejeita endereço de cliente fora de loopback, mesmo com cabeçalho Host forjado, e exige token para a API.
- Token aleatório em `.auton/token`, ignorado pelo Git. A página inicial não contém dados; o navegador envia o token a cada chamada da API. Origem externa é bloqueada em requisições de alteração.
- Ferramentas permitidas são somente criação de ficha simulada, briefing interno e avaliação. Chamadas a e-mail, shell, web e pagamentos são negadas pela lista fechada.
- Texto do objetivo é tratado como dado; não altera políticas ou permissões.
- Texto de demandas é dado não confiável. A linha de produção apenas o armazena e usa em documentos internos escapados na interface; não interpreta instruções desse texto nem executa ferramentas externas.
- Não execute código produzido por modelo neste host. Docker/WSL não estavam disponíveis na inspeção inicial. `venv` só organiza dependências.
- Banco e backups são limitados à pasta do projeto. A restauração aceita apenas origem em `.auton/backups` e arquivo novo em `.auton`; a API não recebe caminhos de arquivo.
- Para uso futuro com dados sensíveis, acrescentar criptografia em repouso, rotação do token, isolamento de processo e backups testados.
