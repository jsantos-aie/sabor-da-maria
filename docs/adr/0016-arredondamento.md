# ADR-0016: Arredondar só na saída, com meio centavo para cima

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD R11 e pendência do [ADR-0007](0007-dinheiro-em-decimal.md)

## Contexto

O custo por grama tem frações de centavo: o azeite custa R$ 0,06198 por ml, e 100 ml dão R$ 6,198. O PRD espera R$ 6,20. O ADR-0007 deixou a regra de arredondamento para ser fixada com os testes da etapa 2.

## Decisão

- As contas correm com o valor exato. O arredondamento acontece uma vez, na saída, em `dinheiro.centavos()`. Nenhum outro lugar do código arredonda.
- A regra é meio centavo para cima (`ROUND_HALF_UP`): R$ 2,675 vira R$ 2,68, como na calculadora dela.
- O resultado guarda os dois: `valor_exato`, para somas futuras, e `valor`, em centavos, para mostrar.
- O custo unitário é mostrado com as casas que tem (R$ 0,014 por g), sem arredondar para centavos, para a conta fechar quando ela conferir.
- `centavos()` recusa `float`.

O preço mínimo da R9 ("arredondado para cima") é outra regra e será tratado na etapa 4.

## O que custa

- A soma dos valores mostrados pode diferir em um centavo do total mostrado, porque o total é arredondado a partir da soma exata. A etapa 4 precisa explicar isso a ela quando acontecer.
- Quem escrever código novo precisa lembrar de somar `valor_exato`, e não `valor`.

## Mudaria quando

Ela estranhar a diferença de um centavo entre parcelas e total. A saída seria arredondar cada parcela e somar as parcelas arredondadas, aceitando um CMV levemente diferente do exato.

## Alternativas descartadas

- **Arredondamento bancário (meio para o par):** padrão do `Decimal`, mas R$ 2,675 viraria R$ 2,68 e R$ 2,665 viraria R$ 2,66. Ela não reconheceria a regra.
- **Arredondar o custo unitário antes de multiplicar:** R$ 0,014 por g viraria R$ 0,01, e 200 g de frango custariam R$ 2,00.
- **Sempre para cima:** protege a margem, mas a conta deixa de bater com a calculadora. Fica reservado para o preço mínimo.
