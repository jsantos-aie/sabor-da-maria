# ADR-0019: Exigências com três estados, incluindo `com_ressalva`

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD §7.3 e Etapa 3 ("tenho forno, mas às vezes apaga")

## Contexto

No [ADR-0005](0005-estado-no-sqlite.md), "ninguém perguntou" (linha ausente no banco) já é diferente de "não tem" (`nao`). Faltava decidir como guardar uma resposta parcial ou condicional, como *"tenho forno, mas às vezes apaga"* ou *"meu liquidificador esquenta se bater coisa pesada"*.

Reduzir para `sim` esconde um risco real de a Dona Maria não conseguir entregar o prato. Reduzir para `nao` bloqueia desnecessariamente pratos que ela consegue adaptar.

## Decisão

As respostas em `respostas` usam três estados (`sim`, `nao`, `com_ressalva`), além da ausência da linha (`nao_perguntado`):

- `sim`: atende à exigência.
- `nao`: torna qualquer prato que exija o item `inviavel`, sem exceção.
- `com_ressalva`: **não** libera automaticamente o prato. O `avaliar_receita` devolve `situacao: "precisa_confirmar_ressalva"` com a `frase_original` dela e pede confirmação explícita para aquele prato. Só quando o item entra em `ressalvas_confirmadas` o prato passa a `viavel`, ainda carregando o aviso com a frase original.

Passar um item com status `nao` ou `nao_perguntado` em `ressalvas_confirmadas` não surte efeito.

## O que custa

- Um estado e uma situação de retorno a mais para o modelo entender e explicar.
- Em uma receita com equipamento de ressalva, há um turno extra de confirmação explícita por prato.
- A confirmação por prato é verificada na chamada da ferramenta; garantir que o modelo só passe `ressalvas_confirmadas` depois da resposta real dela ainda depende de prompt e dos testes da etapa 6.

## Mudaria quando

A Dona Maria preferir que determinados equipamentos com ressalva bloqueiem sempre sem opção de confirmar, ou se os testes da etapa 6 mostrarem o modelo confirmando ressalvas sozinho.

## Alternativas descartadas

- **Dois estados (`sim`/`nao`) + observação livre:** o código não conseguiria distinguir uma ressalva de um `sim` simples e dependeria do prompt para avisar.
- **`com_ressalva` apenas com aviso, sem bloquear a viabilidade:** fácil de o modelo ignorar o aviso e aprovar um prato arriscado.