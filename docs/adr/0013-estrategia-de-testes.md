# ADR-0013: Contas testadas sem modelo, conversas testadas com repetição

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD Etapa 2 ("Testes, escritos antes do código") e Etapa 6

## Contexto

O sistema tem duas partes de natureza diferente. As contas e regras são determinísticas: a mesma entrada dá sempre a mesma saída. A conversa não é: o modelo varia de uma rodada para outra.

## Decisão

Dois tipos de teste, cada um para uma parte:

1. **Testes de domínio, com `pytest`.** Cobrem contas, unidades, viabilidade, aceite e desfazer. Rodam sem Hermes, sem MCP, sem rede e sem gastar tokens. São escritos antes do código, a partir das tabelas do PRD.
2. **Conversas de teste, na etapa 6.** Cada conversa roda mais de uma vez. As marcadas como críticas precisam passar em todas as rodadas.

Cada etapa só termina quando o seu "pronto quando" for verdade. Um erro de conta é sempre corrigido no domínio e coberto por um teste do tipo 1, nunca ajustando o prompt.

A escolha do modelo sai das conversas do tipo 2, e não de preferência.

## O que custa

- As conversas de teste gastam tokens e tempo, multiplicados pelo número de rodadas.
- "Passou em todas as rodadas" não prova que passa sempre. Só reduz a chance de não ter visto a falha.
- Falta decidir como as conversas são executadas e julgadas (à mão ou por roteiro). Fica para a etapa 6.

## Mudaria quando

Uma falha aparecer em uso real sem ter aparecido nas rodadas. Aí o número de rodadas sobe ou a regra desce para o código.

## Alternativas descartadas

- **Testar tudo pela conversa:** lento, caro e instável para verificar uma divisão.
- **Uma rodada por conversa:** um acerto por sorte passaria como garantia.
