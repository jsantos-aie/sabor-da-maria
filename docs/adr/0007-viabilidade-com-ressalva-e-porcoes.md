# ADR-0007: Exigências com ressalva e porções ajustáveis

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD §7.3, §7.4 e etapa 3

## Contexto

Duas decisões ficaram em aberto no PRD para a etapa 3:

1. Como modelar respostas parciais como *"tenho forno, mas às vezes apaga"* — reduzir para `sim` esconde risco real; reduzir para `nao` bloqueia pratos que ela consegue adaptar.
2. Qual número de porções usar na avaliação (e no CMV da etapa 4): o rendimento da receita ou a quantidade de marmitas que ela pretende vender.

## Decisão

- **Três estados + ausência para exigências:** além de `nao_perguntado` (linha ausente), cada resposta tem status `sim`, `nao` ou `com_ressalva`:
  - `nao`: bloqueia o prato como `inviavel`, sem exceção.
  - `com_ressalva`: `avaliar_receita` devolve `precisa_confirmar_ressalva` com a `frase_original` dela. Só vira `viavel` quando o item entra em `ressalvas_confirmadas` (e ainda carrega o aviso com a frase original).
  - Passar um item `nao` ou `nao_perguntado` em `ressalvas_confirmadas` não surte efeito.
- **Porções:** `porcoes_receita` é o padrão obrigatório; `porcoes_delivery` é opcional (`0` = não informado). O campo `origem_porcoes` deixa explícito de onde veio o número.

## O que custa

- Um turno extra de confirmação explícita por prato quando há equipamento com ressalva.
- Garantir que o modelo só envie `ressalvas_confirmadas` após confirmação real dela depende do prompt, validado em rodadas repetidas na etapa 6 ([avaliacao-etapa-6.md](../avaliacao-etapa-6.md)).

## Mudaria quando

Novas rodadas de avaliação mostrarem o modelo confirmando ressalvas sozinho, ou o uso real mostrar que ela quase sempre diverge do rendimento da receita e precisa confirmar `porcoes_delivery` antes de ver preços.

## Alternativas descartadas

- **Dois estados (`sim`/`nao`) + nota livre:** o código não distinguiria ressalva de um `sim`.
- **`com_ressalva` apenas como aviso sem travar:** fácil de o modelo ignorar o aviso.
- **Sempre perguntar porções antes de avaliar:** atrito desnecessário quando ela aceita o rendimento padrão.
