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
| [0015](0015-servidor-dentro-do-perfil.md) | O servidor viaja dentro do perfil instalado | Aceita | PRD Etapa 2 |
| [0016](0016-arredondamento.md) | Arredondar só na saída, com meio centavo para cima | Aceita | PRD R11 |
| [0017](0017-a-ferramenta-faz-a-conta.md) | A ferramenta faz a conta e devolve o texto pronto | Aceita | PRD §2 e Etapa 2 |
| [0018](0018-so-o-servidor-na-conversa.md) | Na conversa, só as ferramentas do servidor do projeto | Aceita | PRD Etapa 2 |
| [0019](0019-exigencias-com-ressalva.md) | Exigências com três estados, incluindo `com_ressalva` | Aceita | PRD §7.3 e Etapa 3 |
| [0020](0020-porcoes-da-receita-e-do-delivery.md) | Rendimento da receita como padrão de porções, com ajuste opcional para o delivery | Aceita | PRD §7.4 e Etapa 3 |
| [0021](0021-peso-de-unidade-no-sqlite.md) | Peso de unidade persistido no SQLite e convertido em código | Aceita | Etapa 3 e ADR-0017 |

"Origem" diz de onde a decisão veio. As marcadas como **Configuração inicial** foram tomadas ao montar o ambiente e não estavam no PRD: vale revisar. O ADR-0017 amplia a ferramenta descrita no PRD: também vale revisar.

## Em aberto

Ainda não são ADRs, porque não há decisão. Cada uma ganha um número quando for fechada.

| Pergunta | Onde aparece | Como decidir |
| :--- | :--- | :--- |
| Qual modelo usar | PRD §7.2 | Pelas conversas da etapa 6, e não por preferência. Até lá o ambiente usa `gemini-4-neon`, só para o Hermes responder |

As duas perguntas da etapa 2 (o caminho do servidor depois da instalação e o MCP com a lista de ferramentas reduzida) foram respondidas na prática: ver [ADR-0015](0015-servidor-dentro-do-perfil.md) e [ADR-0018](0018-so-o-servidor-na-conversa.md).

As duas decisões abertas da etapa 3 (equipamento com ressalva e porções por prato) foram fechadas em [ADR-0019](0019-exigencias-com-ressalva.md) e [ADR-0020](0020-porcoes-da-receita-e-do-delivery.md).

A data de entrega (PRD §7.1) também está em aberto, mas não é decisão de arquitetura.

## Como criar um ADR

1. Copie `0000-modelo.md` para `NNNN-titulo-curto.md`, com o próximo número.
2. Preencha e adicione a linha no índice acima.
3. Um ADR aceito não é reescrito. Se a decisão mudar, crie outro e marque o antigo como `Substituída por ADR-NNNN`.
