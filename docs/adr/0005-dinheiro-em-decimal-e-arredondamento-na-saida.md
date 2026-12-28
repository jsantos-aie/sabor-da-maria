# ADR-0005: Dinheiro em `Decimal` e arredondamento só na saída

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD R11 e etapa 2

## Contexto

Custos unitários têm frações de centavo (ex.: azeite a R$ 0,06198 por ml; 100 ml = R$ 6,198 → R$ 6,20). Usar `float` introduz erro binário e arredondar antes da hora distorce somas de CMV e preço.

## Decisão

- Todo valor monetário e quantidade no domínio usa `Decimal`. Números recebidos como `float` do JSON ou da planilha passam por `str()` antes da conversão (`unidades.para_decimal`).
- As contas correm com o valor exato (`valor_exato`), sempre multiplicando antes de dividir para evitar dízima prematura (`despensa.py` e `cardapio.py`), e consumindo lotes de `estoque_extra` em ordem FIFO pura. O arredondamento acontece uma única vez, na saída, em `dinheiro.centavos()`, que recusa `float`.
- Regra geral: meio centavo para cima (`ROUND_HALF_UP`), igual à calculadora dela. O custo unitário é exibido com as casas que tem (`R$ 0,014 por g`) para a conta bater ao conferir.
- O preço mínimo da R9 (`CMV ÷ 0,90`, arredondado para cima) usa `ROUND_CEILING` em `dinheiro.centavos_para_cima()` com limpeza de ruído de 28º dígito (`1e-12`), e `_lucro_exibido` evita *double-rounding* em `,X5` ([ADR-0009](0009-aceite-transacional-sobras-e-precos.md)).

## O que custa

- A soma dos valores individuais exibidos pode diferir em R$ 0,01 do total arredondado a partir da soma exata; em `calcular_precos`, quando isso ocorre, o servidor devolve `aviso_arredondamento` explícito.
- Código novo precisa sempre somar `valor_exato`, nunca `valor`.

## Mudaria quando

A Dona Maria estranhar a diferença de 1 centavo entre parcelas e total (exigindo arredondar parcela a parcela).

## Alternativas descartadas

- **`float`:** erro binário de ponto flutuante.
- **Arredondamento bancário (padrão do `Decimal`):** R$ 2,665 viraria R$ 2,66 e R$ 2,675 viraria R$ 2,68 — confuso para ela conferir.
- **Arredondar custo unitário antes de multiplicar:** R$ 0,014 viraria R$ 0,01, distorcendo 200 g de frango de R$ 2,80 para R$ 2,00.
