# Integração futura com ChatGPT Plus na central

## Diagnóstico oficial em 21/12/2026

- [Sign in with ChatGPT para apps locais](https://developers.openai.com/siwc/token-sharing-open-source) permite solicitar autorização do usuário para usar seu plano em requisições elegíveis à Responses API. Não dá acesso às conversas dele. O [guia oficial](https://developers.openai.com/cookbook/articles/sign-in-with-chatgpt) inclui projetos pessoais executados localmente; a [página de disponibilidade](https://developers.openai.com/siwc/quickstart) condiciona o uso à elegibilidade e autorização. A elegibilidade real do Auton e da conta ainda não foi testada.
- O [Codex app-server](https://learn.chatgpt.com/docs/app-server) oferece conversa, histórico, aprovações e eventos pela conexão local `stdio`. A documentação descreve login gerenciado `chatgpt` e leitura do tipo de plano; para apps locais que já usam essa autenticação, permite continuidade, mas recomenda migrar para Sign in with ChatGPT. Ela proíbe o uso desse login do app-server em serviços comerciais ou hospedados. O Auton é local e pessoal, mas ainda não ativou esse mecanismo.
- O [Codex SDK](https://learn.chatgpt.com/docs/codex-sdk) também integra agentes programaticamente. Para esta central, o app-server descreve melhor as aprovações e eventos. Nenhum dos dois cria isolamento de arquivos pessoais automaticamente.

## Fluxo alvo

1. A pessoa conversa e aprova na central do Auton. O Auton registra objetivo, orçamento de esforço, risco e fontes permitidas.
2. Coletor econômico organiza demandas já autorizadas. Casos simples seguem por regras, sem chamada a modelo.
3. Curador forte analisa cada demanda e entrega escolha, incertezas e guia estruturado. Sua saída é dado não confiável e passa por validação e revisão. O contexto enviado deve conter somente dados escolhidos dentro do projeto.
4. Construtor econômico recebe o guia e produz artefato interno. Até existir sandbox de sistema, não executa código gerado nem comandos propostos pelo modelo.
5. Avaliador confere critérios e proveniência; ações externas, orçamento, permissões e promoção de skill exigem aprovação na central.

## Próximo incremento técnico

Implementar primeiro um provedor de **inferência sem ferramentas** via Sign in with ChatGPT, sujeito à elegibilidade real, para curadoria e planejamento dentro da central. O fluxo de autorização deve começar apenas por ação explícita de Matheus, usar navegador oficial, guardar tokens fora do Git e mostrar plano/limites reais sem prometer custo zero ou uso ilimitado. Não ler sessão ou token do Codex existente. Manter Ollama e baseline como rotas independentes. Testar com respostas simuladas antes de autenticar; depois fazer um ensaio pequeno autorizado e medir latência, tokens informados e qualidade.

Para usar Codex como construtor com ferramentas, integrar app-server por `stdio`, com eventos e aprovações na central, somente após validar isolamento de leitura e execução no Windows. `read-only` de escrita e `.venv` não provam que arquivos pessoais são ilegíveis. Até lá o construtor produz apenas texto e dados internos.

**Estado atual:** nenhum login ChatGPT foi iniciado; não houve leitura de credenciais nem chamada ao provedor. A central já oferece conversa com proposta, aprovação/rejeição/cancelamento e retomada persistida. Regras locais atendem tarefas simples e um provedor fake simula a classe forte em tarefas mais difíceis; a UI mostra rota desejada versus usada. Isso não é uma conexão ao ChatGPT. O fluxo antigo de copiar/importar foi retirado. Dados de execuções antigas permanecem preservados e pausados.
