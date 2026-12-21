# Segurança

Na conversa, `rules` e `fake_capable` produzem texto local fixo e não recebem ferramentas de arquivo, shell ou rede. A rota real `siwc_responses` fica fechada até login autorizado, carregamento do catálogo da conta, escolha de modelo e aprovação do turno. Risco alto permanece bloqueado.
O caminho `siwc_responses` usa OAuth iniciado por clique e só permite inferência textual após aprovação. A sessão fica em memória; dados de token não entram em `.auton`, no banco ou na UI. A seleção de modelo é validada pelo catálogo retornado à conta. O callback aceita acesso sem token da API local apenas para receber o código OAuth, mas exige `state` válido, assinatura de ID token, nonce, audiência e escopos. Nunca segue links fornecidos pela entrada de usuário/modelo nem executa ferramentas. O cancelamento durante uma chamada em curso descarta o resultado, mas pode não parar o consumo já iniciado.

- Bind em `127.0.0.1`; middleware também rejeita endereço de cliente fora de loopback, mesmo com cabeçalho Host forjado, e exige token para a API.
- Token aleatório em `.auton/token`, ignorado pelo Git. A página inicial não contém dados; o navegador envia o token a cada chamada da API. Origem externa é bloqueada em requisições de alteração.
- Ferramentas permitidas são somente criação de ficha simulada, briefing interno e avaliação. Chamadas a e-mail, shell, web e pagamentos são negadas pela lista fechada.
- Texto do objetivo é tratado como dado; não altera políticas ou permissões.
- Texto de demandas é dado não confiável. A linha de produção apenas o armazena e usa em documentos internos escapados na interface; não interpreta instruções desse texto nem executa ferramentas externas.
- Não execute código produzido por modelo neste host. Docker/WSL não estavam disponíveis na inspeção inicial. `venv` só organiza dependências.
- Banco e backups são limitados à pasta do projeto. A restauração aceita apenas origem em `.auton/backups` e arquivo novo em `.auton`; a API não recebe caminhos de arquivo.
- Para uso futuro com dados sensíveis, acrescentar criptografia em repouso, rotação do token, isolamento de processo e backups testados.
