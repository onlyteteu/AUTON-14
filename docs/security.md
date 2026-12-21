# Segurança

- Bind exclusivo em `127.0.0.1`; middleware rejeita host fora de loopback e exige token para a API.
- Token aleatório em `.auton/token`, ignorado pelo Git. A página inicial não contém dados; o navegador envia o token a cada chamada da API. Origem externa é bloqueada em requisições de alteração.
- Ferramentas permitidas são somente criação de ficha simulada, briefing interno e avaliação. Chamadas a e-mail, shell, web e pagamentos são negadas pela lista fechada.
- Texto do objetivo é tratado como dado; não altera políticas ou permissões.
- Não execute código produzido por modelo neste host. Docker/WSL não estavam disponíveis na inspeção inicial. `venv` só organiza dependências.
- Para uso futuro com dados sensíveis, acrescentar criptografia em repouso, rotação do token, isolamento de processo e backups testados.
