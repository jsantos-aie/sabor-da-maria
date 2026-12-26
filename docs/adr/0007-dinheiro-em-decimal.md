# ADR-0007: Dinheiro em `Decimal`

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD R11

## Contexto

O sistema divide preço por quantidade (R1), soma custos (R5) e calcula preço e lucro (R9). Em `float`, contas como 30,99 ÷ 500 × 100 acumulam erro de representação, e o centavo pode sair diferente do que ela conferiria na calculadora. Os testes da etapa 2 exigem valores exatos (R$ 2,80, R$ 1,23, R$ 6,20).

## Decisão

Todo valor em dinheiro e toda quantidade que entra em conta de dinheiro usa `decimal.Decimal`. Nunca `float`.

- A planilha entrega os preços como `float` (por exemplo `24.9`). A conversão passa por `str()` antes de virar `Decimal`, para não carregar o erro binário.
- O arredondamento acontece só na saída, em um lugar só do código.
- "Não encontrado" e "sem custo por grama" nunca viram zero: são respostas próprias, com o motivo.

## O que custa

- Código mais verboso, e um `float` que escape estraga a conta sem dar erro. Os testes comparam com `Decimal`, não com `float`.
- A borda MCP troca JSON, que não tem decimal: os valores saem como texto.
- A regra de arredondamento precisa ser escolhida e escrita. O PRD define "para cima" no preço mínimo (R9); para os demais valores, a regra é fixada junto com os testes da etapa 2.

## Mudaria quando

Não muda. É regra de negócio do PRD.

## Alternativas descartadas

- **`float` com arredondamento no fim:** o erro aparece em somas e divisões antes do arredondamento.
- **Inteiros em centavos:** exato para somar, mas o custo por grama tem frações de centavo (R$ 0,014 por grama de frango).
