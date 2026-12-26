# ADR-0020: Rendimento da receita como padrão de porções, com ajuste opcional para o delivery

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD §7.4 e Etapa 3

## Contexto

O número de porções de um prato afeta a avaliação da receita e, na etapa 4, divide o custo total para calcular o CMV por porção (R5). Uma receita encontrada ou digitada costuma trazer um rendimento padrão (ex.: 4 porções), mas no delivery a Dona Maria pode montar marmitas maiores ou menores (ex.: 6 porções com os mesmos ingredientes).

## Decisão

`avaliar_receita` recebe `porcoes_receita` (obrigatório, inteiro positivo) e `porcoes_delivery` (opcional; `0` quer dizer não informado, mantendo o esquema simples do [ADR-0017](0017-a-ferramenta-faz-a-conta.md)).

- Sem `porcoes_delivery`, usa-se `porcoes_receita`, e `origem_porcoes` registra que veio do rendimento da receita.
- Com `porcoes_delivery`, usa-se o número definido por ela, e `origem_porcoes` registra o ajuste junto ao rendimento original da receita.

## O que custa

- O agente precisa manter clara na conversa a diferença entre "a receita diz X" e "eu vou vender Y porções".
- Sem um ajuste explícito, pratos com porção de delivery muito diferente da receita terão CMV baseado no rendimento da receita até ela ajustar.

## Mudaria quando

Na etapa 4 ou nas conversas da etapa 6, ficar claro que ela quase sempre diverge do rendimento da receita e precisa confirmar `porcoes_delivery` antes de ver qualquer preço.

## Alternativas descartadas

- **Sempre perguntar antes de avaliar:** gera atrito extra mesmo quando ela aceita o rendimento padrão.
- **Usar sempre `porcoes_receita` sem ajuste:** impede adequar o tamanho da marmita ao delivery.