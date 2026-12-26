# Decisões de arquitetura (ADRs)

Cada arquivo registra uma decisão: o contexto, o que foi decidido, o que ela custa e quando mudaríamos de ideia.
O formato está em [0000-modelo.md](0000-modelo.md) e a regra de uso em [ADR-0001](0001-registrar-decisoes-em-adrs.md).

## Índice

| ADR | Decisão | Status | Origem |
| :--- | :--- | :--- | :--- |
| [0001](0001-registrar-decisoes-em-adrs.md) | Registrar decisões em ADRs | Aceita | Pedido do projeto |
| [0002](0002-o-modelo-conversa-o-codigo-decide.md) | O modelo conversa, o código decide | Aceita | PRD §2 |
| [0003](0003-perfil-do-hermes-sem-fork.md) | Perfil do Hermes, sem fork | Aceita | PRD §6 |
| [0004](0004-regras-em-servidor-mcp.md) | Regras de negócio em um servidor MCP, com domínio isolado | Aceita | PRD §6 e Etapa 2 |
| [0005](0005-estado-no-sqlite.md) | Estado no SQLite, e não na memória do Hermes | Aceita | PRD §6 e Etapa 3 |
| [0006](0006-um-agente-so.md) | Um agente só | Aceita | PRD §6 |
| [0007](0007-dinheiro-em-decimal.md) | Dinheiro em `Decimal` | Aceita | PRD R11 |
| [0008](0008-superficie-minima-de-ferramentas.md) | Superfície mínima de ferramentas | Aceita | PRD Etapas 1 e 2 |
| [0009](0009-uv-e-projeto-sem-empacotamento.md) | `uv` e projeto sem empacotamento em `servidor/` | Aceita | Configuração inicial |
| [0010](0010-planilha-somente-leitura.md) | Planilha versionada e somente leitura | Aceita | PRD Etapa 2 |
| [0011](0011-texto-da-web-e-dado.md) | Texto da web é dado, não instrução | Aceita | PRD Etapa 5 |
| [0012](0012-git-e-github.md) | Git e GitHub, um repositório só | Aceita | Pedido do projeto |
| [0013](0013-estrategia-de-testes.md) | Contas testadas sem modelo, conversas testadas com repetição | Aceita | PRD Etapas 2 e 6 |
| [0014](0014-vulnerabilidades-antes-de-avancar.md) | Nenhuma etapa avança com vulnerabilidade que tenha correção | Aceita | Pedido do projeto |

"Origem" diz de onde a decisão veio. As marcadas como **Configuração inicial** foram tomadas ao montar o ambiente e não estavam no PRD: vale revisar.

## Em aberto

Ainda não são ADRs, porque não há decisão. Cada uma ganha um número quando for fechada.

| Pergunta | Onde aparece | Como decidir |
| :--- | :--- | :--- |
| Qual modelo usar | PRD §7.2 | Pelas conversas da etapa 6, e não por preferência. Até lá o ambiente usa `gemini-4-neon`, só para o Hermes responder |
| Como guardar um equipamento com ressalva ("tenho forno, mas às vezes apaga") | PRD §7.3, Etapa 3 | Ao desenhar `registrar_resposta` |
| Quantas porções por prato: o que a receita diz ou o que ela pretende vender | PRD §7.4 | Ao desenhar `avaliar_receita` e o CMV |
| O caminho do servidor MCP funciona depois que o perfil é instalado em outra pasta? | Etapa 2 | Conferir na prática. A documentação do Hermes diz que o instalador não copia `servidor/` nem `dados/` por padrão (ver [ADR-0012](0012-git-e-github.md)) |
| Com a lista de ferramentas reduzida, o servidor MCP continua disponível? | Etapa 2 | Conferir na prática |

A data de entrega (PRD §7.1) também está em aberto, mas não é decisão de arquitetura.

## Como criar um ADR

1. Copie `0000-modelo.md` para `NNNN-titulo-curto.md`, com o próximo número.
2. Preencha e adicione a linha no índice acima.
3. Um ADR aceito não é reescrito. Se a decisão mudar, crie outro e marque o antigo como `Substituída por ADR-NNNN`.
