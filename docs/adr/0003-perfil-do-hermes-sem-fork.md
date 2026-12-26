# ADR-0003: Perfil do Hermes, sem fork

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD §6 e cabeçalho ("instalado e customizado. Não é um fork")

## Contexto

O agente usa o Hermes Agent (Nous Research) para conduzir a conversa. O Hermes pode ser customizado por um perfil: identidade (`SOUL.md`), configuração (`config.yaml`) e os servidores MCP ligados a ele.

## Decisão

O Hermes é instalado na máquina, fora do repositório, pelo instalador oficial. O repositório contém só o perfil (`distribution.yaml`, `SOUL.md`, `config.yaml`) e o servidor de ferramentas. Nenhum arquivo do Hermes é copiado ou alterado.

## O que custa

- Dependo do que o Hermes permite configurar. Se o laço do agente precisar de um comportamento que o perfil não oferece, não há como.
- O comportamento pode mudar entre versões do Hermes. A versão usada fica anotada no README.
- Ao atualizar um perfil já instalado, o Hermes preserva o `config.yaml` de quem instalou. Uma mudança na lista de ferramentas só chega com `hermes profile update --force-config`.
- Dois pontos só se confirmam na prática, na etapa 2: o caminho do servidor depois que o perfil é instalado em outra pasta, e se o MCP continua disponível com a lista de ferramentas reduzida.

## Mudaria quando

Precisar mexer dentro do laço do agente.

## Alternativas descartadas

- **Fork do Hermes:** controle total, mas passo a manter um agente inteiro e a acompanhar as atualizações dele em 7 dias de projeto.
- **Agente próprio, do zero:** refaz o que o Hermes já resolve (conversa, chamadas de ferramenta, busca na web).
