# Integração futura com ChatGPT Plus na central

## Diagnóstico oficial em 21/12/2026

- [Sign in with ChatGPT para apps locais](https://developers.openai.com/siwc/token-sharing-open-source) permite solicitar autorização do usuário para usar seu plano em requisições elegíveis à Responses API. Não dá acesso às conversas dele. O [guia oficial](https://developers.openai.com/cookbook/articles/sign-in-with-chatgpt) inclui projetos pessoais executados localmente; a [página de disponibilidade](https://developers.openai.com/siwc/quickstart) condiciona o uso à elegibilidade e autorização. Um único ensaio real do Auton concluiu com uso reportado, mas isso não garante acesso futuro a todo modelo ou uso ilimitado.
- O [Codex app-server](https://learn.chatgpt.com/docs/app-server) oferece conversa, histórico, aprovações e eventos pela conexão local `stdio`. A documentação descreve login gerenciado `chatgpt` e leitura do tipo de plano; para apps locais que já usam essa autenticação, permite continuidade, mas recomenda migrar para Sign in with ChatGPT. Ela proíbe o uso desse login do app-server em serviços comerciais ou hospedados. O Auton é local e pessoal, mas ainda não ativou esse mecanismo.
- O [Codex SDK](https://learn.chatgpt.com/docs/codex-sdk) também integra agentes programaticamente. Para esta central, o app-server descreve melhor as aprovações e eventos. Nenhum dos dois cria isolamento de arquivos pessoais automaticamente.

## Fluxo alvo

1. A pessoa conversa e aprova na central do Auton. O Auton registra objetivo, orçamento de esforço, risco e fontes permitidas.
2. Coletor econômico organiza demandas já autorizadas. Casos simples seguem por regras, sem chamada a modelo.
3. Curador forte analisa cada demanda e entrega escolha, incertezas e guia estruturado. Sua saída é dado não confiável e passa por validação e revisão. O contexto enviado deve conter somente dados escolhidos dentro do projeto.
4. Construtor econômico recebe o guia e produz artefato interno. Até existir sandbox de sistema, não executa código gerado nem comandos propostos pelo modelo.
5. Avaliador confere critérios e proveniência; ações externas, orçamento, permissões e promoção de skill exigem aprovação na central.

## Próximo incremento técnico

Após novo login, repetir o caso ambíguo **pela interface da central** com UTF-8 intacto e revisão humana. O primeiro ensaio real foi concluído, mas o enunciado passado por terminal perdeu acentos e não serve para comparar modelos. O fluxo de autorização começa somente por ação explícita na central e usa o navegador oficial. O token fica apenas em memória; a central não lê sessão ou token do Codex existente. Manter Ollama e baseline como rotas independentes.

Para usar Codex como construtor com ferramentas, integrar app-server por `stdio`, com eventos e aprovações na central, somente após validar isolamento de leitura e execução no Windows. `read-only` de escrita e `.venv` não provam que arquivos pessoais são ilegíveis. Até lá o construtor produz apenas texto e dados internos.

**Estado atual:** o fluxo Sign in with ChatGPT foi implementado e testado com HTTP/OAuth falsos. Matheus realizou login pela central e autorizou um ensaio real pequeno: uma resposta concluída com `gpt-6.1-sol`, 400 tokens de entrada, 220 de saída e 5.952 ms. A estrutura passou na rubrica, mas o enunciado foi alterado por codificação no terminal de teste; o histórico marca essa limitação. O servidor foi reiniciado depois para carregar a nova central, então a sessão em memória está desconectada. Um clique explícito inicia OAuth com PKCE, `state` e `nonce`; o callback no loopback verifica assinatura do ID token por JWKS, audiência, emissor, nonce e escopos. A inferência é restrita a texto e exige proposta e aprovação por turno; envia `store=false`, `stream=true`, sem ferramentas. Falha, interrupção, expiração e ausência de `response.completed` não contam como sucesso. Regras e fake permanecem para treino.

Esta é uma integração para projeto **pessoal local**, conforme o [guia oficial](https://developers.openai.com/cookbook/articles/sign-in-with-chatgpt). A [página de disponibilidade](https://developers.openai.com/siwc/quickstart) também menciona clientes privados selecionados; a elegibilidade do Auton e da conta só será conhecida após consentimento e uma requisição autorizada. O Auton não acessa conversas já existentes. O cancelamento de uma inferência em curso descarta o resultado, mas não garante interrupção imediata da requisição remota. Não há revogação remota nem refresh automático nesta primeira sessão em memória.
