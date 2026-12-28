# ADR-0006: Ferramentas devolvem texto pronto e esquema simples

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD §2 e etapa 2 (amplia `consultar_despensa` além da assinatura mínima do PRD)

## Contexto

Se uma ferramenta devolvesse apenas custo unitário ou números crus, o modelo teria de multiplicar, formatar ou arredondar por conta própria — abrindo margem para erro de conta. Além disso, o esquema inicial usava tipos "ou nulo" (`anyOf`) e foi simplificado por precaução quando o Gemini falhou durante o desenvolvimento.

## Decisão

- **Sem números crus nas respostas:** todo valor monetário e quantidade sai formatado como texto pronto (`"R$ 2,80"`, `"200 g × R$ 0,014 por g = R$ 2,80"`). Um teste recursivo garante ausência de `int`/`float` nos retornos.
- **Sem `custo_unitario` em listagens ou consultas sem quantidade:** `consultar_despensa()` e `estoque_extra` (na listagem e em `consultar_cardapio`) não expõem `custo_unitario` — apenas consultas com `quantidade` e `unidade` devolvem `custo` e `conta` prontos. A consulta de um único item sem quantidade informa apenas `preco_pago` (ex.: `"R$ 28,00 pagos por 2000 g"`), eliminando o gatilho que induzia multiplicação de cabeça ([ADR-0012](0012-escolha-do-modelo-e-fronteira-do-fluxo.md)).
- **Contrato explícito por `situacao`:** toda resposta traz `situacao` (`calculado`, `sem_custo_nessa_unidade`, `ambiguo`, `nao_encontrado`, `viavel`, `inviavel`, `falta_informacao`, `precisa_confirmar_ressalva`, `registrado`, `aceito`, `desfeito`, `saldo_insuficiente`, `impedido_por_dependencia`, `prato_nao_aceito`, `preco_abaixo_do_minimo`, `definido`, `cardapio`, `erro_no_pedido`, `erro_na_planilha`). Só `calculado` traz `custo`. Nome ambíguo (`"feijão"`) devolve candidatos sem escolher.
- **Parâmetros planos (sem `anyOf`):** campos opcionais usam `""` ou `0` como "não informado". Um teste garante ausência de `anyOf` em todos os esquemas MCP.

## O que custa

- O contrato das respostas fica acoplado ao português e ao formato de apresentação.
- Usar `0` como sentinela impede distinguir "pediu 0 g" de "não informou quantidade".
- A falha inicial do Gemini tinha outra causa (o servidor MCP não subia, ver [ADR-0002](0002-perfil-hermes-sem-fork-e-servidor-mcp.md)); não foi retestado se `anyOf` realmente falharia depois da correção.

## Mudaria quando

Outro cliente (ex.: interface web) precisar consumir os valores estruturados numericamente em vez de texto pronto.

## Alternativas descartadas

- **Devolver só custo unitário ou números crus:** convida o modelo a fazer contas.
- **Escolher automaticamente o item mais parecido em caso ambíguo:** risco de usar ingrediente e preço errados sem ela saber.
