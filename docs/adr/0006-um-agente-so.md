# ADR-0006: Um agente só

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD §5 e §6

## Contexto

O uso é uma pessoa conversando com um agente, com poucas ferramentas (cerca de sete ao fim da etapa 4, mais a busca na web). Vários agentes, fila e nuvem estão fora do escopo.

## Decisão

Um único agente conduz a conversa inteira: despensa, viabilidade, aceite, preço e busca de receitas. Não há subagentes nem roteamento.

## O que custa

- O contexto cresce com a conversa: resultados de busca e de ferramentas se acumulam.
- Um só prompt cobre todas as fases, e o modelo pode escolher a ferramenta errada para o momento.

## Mudaria quando

Os testes da etapa 6 mostrarem erro de escolha de ferramenta.

## Alternativas descartadas

- **Um agente por fase:** resolve um problema que ainda não apareceu e acrescenta a passagem de contexto entre agentes.
