# Decisões de arquitetura (ADRs)

Registramos aqui apenas decisões com **trade-off real** — escolhas triviais de setup (`git`, `uv`, etc.) ficam fora para manter a leitura rápida.

| ADR | Decisão | Resumo |
| :--- | :--- | :--- |
| [0001](0001-o-modelo-conversa-o-codigo-decide.md) | O modelo conversa, o código decide | Divisão de papéis, um agente só e testes em duas camadas |
| [0002](0002-perfil-hermes-sem-fork-e-servidor-mcp.md) | Perfil do Hermes sem fork e servidor MCP | Domínio puro, borda MCP, plugin de perfil, preflight e 4 pegadinhas reais do Hermes |
| [0003](0003-superficie-minima-e-texto-externo-como-dado.md) | Superfície mínima e texto externo como dado | Trava em camadas, `tool_search: off` e defesa contra prompt injection |
| [0004](0004-estado-no-sqlite-e-planilha-somente-leitura.md) | Estado no SQLite e planilha somente leitura | `local/sabor.db` em vez da memória do Hermes; peso de unidade salvo e convertido em código |
| [0005](0005-dinheiro-em-decimal-e-arredondamento-na-saida.md) | Dinheiro em `Decimal` e arredondamento na saída | `ROUND_HALF_UP` só em `dinheiro.centavos()`; `valor_exato` preservado |
| [0006](0006-ferramenta-devolve-texto-pronto.md) | Ferramentas devolvem texto pronto e esquema simples | Zero números crus, sem `custo_unitario` sem quantidade, `situacao` explícita e sem `anyOf` |
| [0007](0007-viabilidade-com-ressalva-e-porcoes.md) | Exigências com ressalva e porções ajustáveis | `sim` / `nao` / `com_ressalva` + confirmação por prato; `porcoes_receita` padrão |
| [0008](0008-auditoria-de-vulnerabilidades.md) | Auditoria de vulnerabilidades por etapa | Sem patches no Hermes; riscos dev/lint Node e `pillow` documentados |
| [0009](0009-aceite-transacional-sobras-e-precos.md) | Aceite transacional, sobras e trava de preço | `BEGIN IMMEDIATE`, `estoque_extra`, `ja_comprou` e `confirmar_prejuizo` |
| [0010](0010-busca-web-medidas-caseiras-e-estimativas.md) | Busca web, medidas caseiras e estimativas | Toolset `web` apenas, `medidas.py`, `url_receita` e `estimativa` no SQLite |
| [0011](0011-context-engineering-memoria-e-progressive-disclosure.md) | Context Engineering, memória e progressive disclosure | ~4,7k tokens fixos, 3 horizontes de memória, dados sob demanda e sem `skills`/`tool_search` |
| [0012](0012-escolha-do-modelo-e-fronteira-do-fluxo.md) | Escolha do modelo e guardrail financeiro | `claude-haiku-5-5` (18/18, 19,4× mais barato), fluxo livre + guardrail em 2 camadas |

## Em aberto

Nenhuma decisão arquitetural em aberto. A escolha do modelo (PRD §7.1) foi fechada no [ADR-0012](0012-escolha-do-modelo-e-fronteira-do-fluxo.md) após o benchmark da etapa 6.

## Quando criar um novo ADR

Apenas se a decisão mudar a arquitetura ou envolver um trade-off não óbvio (ex.: semântica de desfazer prato na etapa 4). Siga a estrutura: Contexto, Decisão, O que custa, Mudaria quando e Alternativas descartadas.
