# ADR-0002: O modelo conversa, o código decide

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD §2

## Contexto

O pior erro possível é a Dona Maria comprar ingredientes para um prato que ela não consegue cozinhar. Um modelo de linguagem erra contas, esquece o que foi dito e pode ser convencido a ceder ("arredonda pra mim"). Pedir no prompt para não fazer isso ajuda, mas não garante.

## Decisão

A responsabilidade é dividida, e a divisão vale para todas as etapas:

| O modelo faz | O código faz |
| :--- | :--- |
| Entende o que ela disse | Guarda o que ela tem e não tem |
| Busca e sugere receitas | Diz se a receita pode ser aceita |
| Escolhe como perguntar | Diz o que falta perguntar |
| Explica a conta | Faz a conta |

Todo valor em reais dito na conversa vem de uma ferramenta. O prompt também pede para não aprovar sem checar, mas quem garante é o código: a ferramenta recusa.

## O que custa

- Cada regra precisa de uma ferramenta e de testes. Dá mais trabalho que escrever a regra no prompt.
- O agente fica menos flexível: o que o código não prevê, ele não aprova.
- O código só controla o que passa por ele. Nada impede o modelo de dizer um número sem chamar a ferramenta. Isso é verificado nas conversas de teste (etapa 6), e não por construção.

## Mudaria quando

Não muda dentro deste projeto. É o princípio que as outras decisões seguem.

## Alternativas descartadas

- **Regras só no prompt:** depende de o modelo obedecer sempre. Uma falha basta para o pior erro acontecer.
- **O modelo calcula e o código confere depois:** o valor errado já teria sido dito a ela.
