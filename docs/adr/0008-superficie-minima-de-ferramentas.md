# ADR-0008: Superfície mínima de ferramentas

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD Etapa 1 ("sem o navegador e sem o controle do computador") e Etapa 2 ("sem terminal e sem edição de arquivos")

## Contexto

O Hermes vem com dezenas de ferramentas: terminal, edição de arquivos, execução de código, navegador, controle do computador, agendador, delegação. O agente da Dona Maria só precisa conversar, chamar o servidor MCP e, na etapa 5, buscar na web.

A etapa 5 traz texto de sites para dentro da conversa. Se uma página conseguir convencer o modelo a agir, o estrago possível é o que as ferramentas ligadas permitem.

## Decisão

Em duas camadas:

1. **Na instalação:** o Hermes é instalado com `--skip-browser --skip-computer-use`. O navegador (Chromium) e o controle do computador (`cua-driver`) não existem na máquina. O serviço em segundo plano (gateway) também não é instalado.
2. **No perfil:** o `config.yaml` liga só o que o agente usa: o servidor MCP do projeto e, a partir da etapa 5, a busca na web. Terminal, edição de arquivos e execução de código ficam desligados.

O critério de pronto da etapa 2 confere isso: "o agente não consegue executar comandos no computador".

> **Nota (2026-12-26):** mesmo sem o serviço instalado, o `hermes chat` sobe sozinho um processo de sessões em segundo plano, que se encerra quando fica ocioso. A configuração do perfil está detalhada no [ADR-0018](0018-so-o-servidor-na-conversa.md).

## O que custa

- A busca de receitas (etapa 5) fica limitada a busca e extração de texto. Página que só carrega com JavaScript não abre.
- O agente não consegue se consertar nem inspecionar o próprio ambiente. Diagnóstico é feito por fora, no terminal.
- A camada 1 vale para a máquina inteira, não só para este perfil. Quem usar o Hermes para outra coisa na mesma máquina precisa reinstalar os componentes (`hermes pm install chromium`).
- O `hermes doctor` passa a mostrar avisos de Chromium e `computer_use` ausentes. São esperados.

## Mudaria quando

A busca da etapa 5 falhar em boa parte das páginas de receita por falta de navegador. Nesse caso volta só o navegador, e nunca o terminal.

## Alternativas descartadas

- **Instalação completa, desligando tudo só no perfil:** uma configuração errada religaria o terminal. Com o componente ausente, não há o que religar.
- **Confiar no prompt ("não execute comandos"):** contra o [ADR-0002](0002-o-modelo-conversa-o-codigo-decide.md).
