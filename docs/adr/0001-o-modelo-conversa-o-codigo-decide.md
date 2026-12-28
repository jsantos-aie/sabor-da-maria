# ADR-0001: O modelo conversa, o código decide

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD §2, §6 e etapas 2 e 6

## Contexto

O pior erro possível é a Dona Maria comprar ingredientes para um prato que não consegue cozinhar, ou vender abaixo do custo por uma conta errada. Um modelo de linguagem erra aritmética, esquece o que foi dito e pode ser convencido a ceder (*"arredonda pra mim"*). Além disso, o uso é de uma pessoa só conversando com um agente e poucas ferramentas.

## Decisão

1. **Divisão clara de papéis:** o modelo entende o texto, escolhe como perguntar e explica a resposta; o código guarda o estado, faz todas as contas e decide se uma receita pode ser aceita. Todo valor em reais dito na conversa precisa vir de uma ferramenta.
2. **Um agente só:** sem subagentes nem roteamento entre fases.
3. **Estratégia de testes em duas camadas:** o domínio puro é testado sem modelo e sem gastar tokens (`pytest`); as conversas reais são testadas com repetição na etapa 6, já que o comportamento do modelo varia.

## O que custa

- Cada regra exige ferramenta e testes próprios, dando mais trabalho que escrever instruções no prompt.
- O contexto cresce com a conversa e o modelo precisa escolher entre todas as ferramentas no mesmo prompt.
- Valores monetários chutados no texto livre hoje são barrados pelo guardrail em duas camadas ([ADR-0012](0012-escolha-do-modelo-e-fronteira-do-fluxo.md)), mas julgamentos não monetários (ex.: confirmar equipamento por engano ou nome genérico sem pista) ainda dependem do prompt e das avaliações repetidas.

## Mudaria quando

Novas rodadas de avaliação ou o uso real mostrarem erro recorrente de escolha de ferramenta ou degradação de contexto (reabrindo um único agente).

## Alternativas descartadas

- **Regras só no prompt:** basta uma falha do modelo para o pior erro acontecer.
- **Vários agentes por fase:** adiciona passagem de contexto para um problema que ainda não existe.
