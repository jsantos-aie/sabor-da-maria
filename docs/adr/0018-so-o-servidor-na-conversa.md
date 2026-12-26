# ADR-0018: Na conversa, só as ferramentas do servidor do projeto

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD Etapa 2 ("sem terminal e sem edição de arquivos"). Diz como o [ADR-0008](0008-superficie-minima-de-ferramentas.md) é configurado

## Contexto

O ADR-0008 decidiu ligar só o necessário. Faltava saber como o Hermes permite isso e conferir o resultado. O perfil padrão entrega 22 ferramentas ao modelo, entre elas `terminal`, `write_file` e `execute_code`.

## Decisão

No `config.yaml` do perfil:

- `platform_toolsets.cli: [sabor]`. Uma lista que cita um servidor MCP liga só esse servidor e nenhuma ferramenta nativa. Nem memória, nem habilidades, nem a ferramenta de perguntas do Hermes.
- `agent.disabled_toolsets` repete terminal, arquivos, execução de código, navegador, controle do computador, delegação e agendador. Essa lista vale mesmo que alguém altere a anterior.
- `tools.tool_search.enabled: off`. Com a busca de ferramentas ligada, o modelo recebia duas ferramentas intermediárias e gastava uma chamada extra por conversa para ler o esquema.
- No servidor, `resources` e `prompts` do MCP ficam desligados.

Conferido de três formas: o Hermes lista todos os conjuntos nativos como desligados; a função dele que monta as ferramentas devolve zero nativas para este perfil; e, pedindo ao agente para rodar `ls` e ler um arquivo, ele responde que não tem essas ferramentas.

## O que custa

- Sem a memória do Hermes, o agente não lembra nada entre conversas até o SQLite entrar (etapa 3).
- Sem a ferramenta de perguntas, toda pergunta a ela é texto corrido, sem opções para clicar.
- A lista vale para a conversa no terminal (`cli`). Se o agente for ligado a Telegram ou WhatsApp, cada plataforma precisa da mesma linha.
- A busca na web da etapa 5 vai exigir reabrir esta lista.
- A terceira conferência depende da palavra do modelo. As duas primeiras, não.

## Mudaria quando

- Etapa 5: entra a busca na web, e só ela.
- O agente passar a atender por outra plataforma.

## Alternativas descartadas

- **Só `disabled_toolsets`:** lista o que proibir. Uma ferramenta nova do Hermes entraria ligada.
- **Manter a memória do Hermes ligada:** ela é texto que o modelo escreve, e nada ali pode ser tratado como exato ([ADR-0005](0005-estado-no-sqlite.md)).
