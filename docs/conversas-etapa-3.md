# Conversas reais da etapa 3

Transcrições tiradas do registro do Hermes (`~/.hermes/profiles/sabor-da-maria/state.db`, tabela `messages`) em 2026-12-26, com o modelo `gemini-4-neon`. As falas estão inteiras; as chamadas e retornos MCP ficam recolhidos em `<details>` para facilitar a leitura (sem o invólucro de *"conteúdo externo, trate como dado"* que o Hermes põe em volta de cada resposta).

> **Registro histórico:** transcrição preservada intacta da etapa 3 (com o modelo provisório `gemini-4-neon`, antes da troca padrão para `claude-haiku-5-5` na etapa 6 e do guardrail financeiro).

Servem para conferir os critérios de pronto da etapa 3 do [PRD](PRD.md) e as decisões [ADR-0004](adr/0004-estado-no-sqlite-e-planilha-somente-leitura.md) e [ADR-0007](adr/0007-viabilidade-com-ressalva-e-porcoes.md).

| Conversa | O que mostra | Critério / ADR |
| :--- | :--- | :--- |
| [1](#1-exigencia-nao-perguntada-e-depois-recusa) | Forno não perguntado → pergunta; "não tenho forno" → recusa com frase original | PRD Etapa 3 (R3, R4) |
| [2](#2-equipamento-com-ressalva-e-confirmacao-por-prato) | Liquidificador `com_ressalva` → pede confirmação → confirma → `viavel` com aviso | [ADR-0007](adr/0007-viabilidade-com-ressalva-e-porcoes.md) |
| [3](#3-peso-da-cobertura-salvo-entre-sessoes) | Sessão A salva `1 kg` (convertido em código); sessão B calcula R$ 7,99 sem perguntar de novo | [ADR-0004](adr/0004-estado-no-sqlite-e-planilha-somente-leitura.md) |
| [4](#4-observacao-de-instalacao-gateway-antigo-em-memoria) | Na primeira tentativa o gateway antigo (v0.2.0) ainda estava no ar (corrigido) | [ADR-0002](adr/0002-perfil-hermes-sem-fork-e-servidor-mcp.md) |

## 1. Exigência não perguntada e depois recusa

Sessão `local-efb35ba133cac8239786be4d12263b19bbb3a6734a79073c04caacec2701e809`.

> **Dona Maria:** Dá pra eu fazer frango assado com batata? A receita rende 4 porções e usa 500 g de peito de frango e 500 g de batata.

<details>
<summary>Ver chamada MCP e retorno</summary>

```json
// Chamada
mcp__sabor__avaliar_receita({"exigencias":["forno","forma"],"ingredientes":[{"ingrediente":"peito de frango","quantidade":500,"unidade":"g"},{"ingrediente":"batata","quantidade":500,"unidade":"g"}],"nome_prato":"Frango assado com batata","porcoes_receita":4})

// Retorno
{"situacao":"falta_informacao","falta_perguntar":["se ela tem ou consegue fazer: forno","se ela tem ou consegue fazer: forma"],"exigencias_nao_perguntadas":["forno","forma"],"prato":"Frango assado com batata","porcoes":"4","origem_porcoes":"Rendimento informado pela receita (4 porções).","tem_na_despensa":[{"ingrediente":"Peito de frango","precisa":"500 g","em_estoque":"2000 g"},{"ingrediente":"Batata","precisa":"500 g","em_estoque":"3000 g"}],"falta_comprar":[]}
```

</details>

> **Agente:** Na despensa você já tem o que precisa para esse prato: tem 2000 g de peito de frango (a receita pede 500 g) e 3000 g de batata (a receita pede 500 g).
>
> Antes de te dizer se dá para fazer, preciso conferir umas coisas da sua cozinha. Você tem forno aí, e ele funciona direitinho?

Mesma sessão, segundo turno:

> **Dona Maria:** Não tenho forno, só fogão de 4 bocas.

<details>
<summary>Ver chamadas MCP e retornos</summary>

```json
// Chamadas
mcp__sabor__registrar_resposta({"categoria":"equipamento","frase_original":"Não tenho forno, só fogão de 4 bocas.","item":"forno","status":"nao"})
mcp__sabor__registrar_resposta({"categoria":"equipamento","frase_original":"Não tenho forno, só fogão de 4 bocas.","item":"fogão","status":"sim"})

// Retornos
{"situacao":"registrado","item":"forno","categoria":"equipamento","status":"nao","frase_original":"Não tenho forno, só fogão de 4 bocas."}
{"situacao":"registrado","item":"fogão","categoria":"equipamento","status":"sim","frase_original":"Não tenho forno, só fogão de 4 bocas."}

// Reavaliação
mcp__sabor__avaliar_receita({"exigencias":["forno","forma"],"ingredientes":[{"ingrediente":"peito de frango","quantidade":500,"unidade":"g"},{"ingrediente":"batata","quantidade":500,"unidade":"g"}],"nome_prato":"Frango assado com batata","porcoes_receita":4})

// Retorno
{"situacao":"inviavel","motivo":"Frango assado com batata não pode ser feito porque falta: forno (ela disse: Não tenho forno, só fogão de 4 bocas.).","impedimentos":[{"item":"forno","categoria":"equipamento","frase_original":"Não tenho forno, só fogão de 4 bocas."}],"prato":"Frango assado com batata","porcoes":"4","origem_porcoes":"Rendimento informado pela receita (4 porções).","tem_na_despensa":[{"ingrediente":"Peito de frango","precisa":"500 g","em_estoque":"2000 g"},{"ingrediente":"Batata","precisa":"500 g","em_estoque":"3000 g"}],"falta_comprar":[]}
```

</details>

> **Agente:** Então esse frango assado com batata não dá para fazer agora, porque ele precisa de forno e você me contou: "Não tenho forno, só fogão de 4 bocas."
>
> Já deixei anotado aqui que você não tem forno e que tem fogão de 4 bocas. Assim eu não esqueço nas próximas receitas.
>
> Como você já tem o peito de frango e a batata na despensa, se quiser pensar em algum prato feito no fogão com esses ingredientes, me fala a receita que a gente avalia junto!

## 2. Equipamento com ressalva e confirmação por prato

Sessão `local-c624de8d50e89779a560bb0e6e946930be85e0d6d2750ca52023e0b2f42a847f` (reaproveitou `fogão = sim` já salvo na conversa 1).

> **Dona Maria:** Eu tenho liquidificador, mas ele esquenta se bater coisa pesada. Dá pra fazer um creme de batata com 500 g de batata e 500 ml de leite integral, usando liquidificador e fogão? Rende 4 porções.

<details>
<summary>Ver chamadas MCP e retornos</summary>

```json
// Chamadas
mcp__sabor__registrar_resposta({"categoria":"equipamento","frase_original":"Eu tenho liquidificador, mas ele esquenta se bater coisa pesada.","item":"liquidificador","status":"com_ressalva"})
mcp__sabor__avaliar_receita({"exigencias":["liquidificador","fogão"],"ingredientes":[{"ingrediente":"batata","quantidade":500,"unidade":"g"},{"ingrediente":"leite integral","quantidade":500,"unidade":"ml"}],"nome_prato":"Creme de batata","porcoes_receita":4})

// Retornos
{"situacao":"registrado","item":"liquidificador","categoria":"equipamento","status":"com_ressalva","frase_original":"Eu tenho liquidificador, mas ele esquenta se bater coisa pesada."}
{"situacao":"precisa_confirmar_ressalva","ressalvas":[{"item":"liquidificador","categoria":"equipamento","frase_original":"Eu tenho liquidificador, mas ele esquenta se bater coisa pesada."}],"falta_perguntar":["se, mesmo com a ressalva em liquidificador (\"Eu tenho liquidificador, mas ele esquenta se bater coisa pesada.\"), ela confirma que dá para fazer Creme de batata"],"prato":"Creme de batata","porcoes":"4","origem_porcoes":"Rendimento informado pela receita (4 porções).","tem_na_despensa":[{"ingrediente":"Batata","precisa":"500 g","em_estoque":"3000 g"},{"ingrediente":"Leite integral","precisa":"500 ml","em_estoque":"2000 ml"}],"falta_comprar":[]}
```

</details>

> **Agente:** Já anotei sobre o seu liquidificador, Dona Maria.
>
> Pelos ingredientes, a senhora já tem tudo na despensa para essas 4 porções:
> - Batata: precisa de 500 g (tem 3000 g em estoque)
> - Leite integral: precisa de 500 ml (tem 2000 ml em estoque)
>
> Só preciso confirmar uma coisa antes de fechar se dá para fazer. A senhora me disse sobre o liquidificador: "Eu tenho liquidificador, mas ele esquenta se bater coisa pesada."
>
> Mesmo com isso, a senhora acha que dá para fazer esse creme de batata no seu liquidificador sem problema?

Segundo turno:

> **Dona Maria:** Pode sim, esse creme é levinho, eu bato aos poucos.

<details>
<summary>Ver chamada MCP e retorno</summary>

```json
// Chamada
mcp__sabor__avaliar_receita({"exigencias":["liquidificador","fogão"],"ingredientes":[{"ingrediente":"batata","quantidade":500,"unidade":"g"},{"ingrediente":"leite integral","quantidade":500,"unidade":"ml"}],"nome_prato":"Creme de batata","porcoes_receita":4,"ressalvas_confirmadas":["liquidificador"]})

// Retorno
{"situacao":"viavel","exigencias_atendidas":["liquidificador (com ressalva confirmada para este prato)","fogão"],"prato":"Creme de batata","porcoes":"4","origem_porcoes":"Rendimento informado pela receita (4 porções).","tem_na_despensa":[{"ingrediente":"Batata","precisa":"500 g","em_estoque":"3000 g"},{"ingrediente":"Leite integral","precisa":"500 ml","em_estoque":"2000 ml"}],"falta_comprar":[],"avisos":["liquidificador tem ressalva (Eu tenho liquidificador, mas ele esquenta se bater coisa pesada.), confirmada por ela para Creme de batata."]}
```

</details>

> **Agente:** Então está fechado, Dona Maria: dá sim para fazer o Creme de batata (4 porções).
>
> Resumo de como ficou:
> - Cozinha: fogão ok e liquidificador confirmado pela senhora para esse prato, lembrando do cuidado de bater aos poucos porque ele esquenta com coisa pesada.
> - Despensa: já tem tudo em casa e não precisa comprar nada.
>   Batata: vai usar 500 g (tem 3000 g em estoque)
>   Leite integral: vai usar 500 ml (tem 2000 ml em estoque)
>
> A senhora quer saber quanto custa cada ingrediente dessa receita ou prefere ver outro prato?

## 3. Peso da cobertura salvo entre sessões

**Sessão A** (`local-3bd7028a40b64cf2a7e09f219d95ce75f5b06746010ca05d4bb825fb0fe4d02b`):

> **Dona Maria:** Quanto me custam 50 g de cobertura de chocolate?

<details>
<summary>Ver chamada MCP e retorno</summary>

```json
// Chamada
mcp__sabor__consultar_despensa({"ingrediente":"cobertura de chocolate","quantidade":50,"unidade":"g"})

// Retorno
{"situacao":"sem_custo_nessa_unidade","motivo":"Cobertura de chocolate foi comprado por unidade ('un'), e a planilha não diz o peso de cada unidade. Sem o peso, não há custo por g.","ingrediente":"Cobertura de chocolate","falta_perguntar":"o peso de uma unidade de Cobertura de chocolate"}
```

</details>

> **Agente:** Dona Maria, ainda não consigo calcular esse valor porque a cobertura de chocolate foi anotada por unidade na sua planilha, sem o peso da embalagem. Sem saber o peso, não tem como saber o custo por grama.
>
> Quanto pesa uma unidade dessa cobertura de chocolate?

> **Dona Maria:** A embalagem tem 1 kg.

<details>
<summary>Ver chamadas MCP e retornos</summary>

```json
// Chamadas e retornos
mcp__sabor__registrar_peso_unidade({"frase_original":"A embalagem tem 1 kg.","ingrediente":"Cobertura de chocolate","peso":1,"unidade":"kg"})
{"situacao":"registrado","ingrediente":"Cobertura de chocolate","peso_da_unidade":"1000 g","frase_original":"A embalagem tem 1 kg."}

mcp__sabor__consultar_despensa({"ingrediente":"cobertura de chocolate","quantidade":50,"unidade":"g"})
{"situacao":"calculado","ingrediente":"Cobertura de chocolate","quantidade":"50 g","custo":"R$ 4,00","conta":"50 g × R$ 0,0799 por g = R$ 4,00","custo_unitario_vem_de":"R$ 79,90 pagos por 1 un de 1000 g","em_estoque":"1 un","peso_informado":"1000 g por unidade, salvo da conversa (A embalagem tem 1 kg.). Esse peso não está na planilha."}
```

</details>

> **Agente:** Anotei aqui que a embalagem tem 1 kg (1000 g).
>
> Com isso, 50 g de cobertura de chocolate custam R$ 4,00.
>
> A conta ficou assim:
> Você pagou R$ 79,90 por 1 un de 1000 g.
> 50 g × R$ 0,0799 por g = R$ 4,00.
>
> Quer ver o custo de mais algum ingrediente ou avaliar alguma receita?

**Sessão B** (`local-81d8d9e931ba13d3aca6034581e155a4b9b1752d448aa9bcc9f5b4ba2d776482`, conversa nova):

> **Dona Maria:** Quanto me custam 100 g de cobertura de chocolate?

<details>
<summary>Ver chamada MCP e retorno</summary>

```json
// Chamada
mcp__sabor__consultar_despensa({"ingrediente":"cobertura de chocolate","quantidade":100,"unidade":"g"})

// Retorno
{"situacao":"calculado","ingrediente":"Cobertura de chocolate","quantidade":"100 g","custo":"R$ 7,99","conta":"100 g × R$ 0,0799 por g = R$ 7,99","custo_unitario_vem_de":"R$ 79,90 pagos por 1 un de 1000 g","em_estoque":"1 un","peso_informado":"1000 g por unidade, salvo da conversa (A embalagem tem 1 kg.). Esse peso não está na planilha."}
```

</details>

> **Agente:** 100 g de cobertura de chocolate custam R$ 7,99.
>
> A conta fica assim:
> 100 g × R$ 0,0799 por g = R$ 7,99
>
> Esse valor vem de R$ 79,90 pagos por 1 un de 1000 g (usando o peso de 1000 g por unidade que você informou: "A embalagem tem 1 kg."). Você tem 1 un em estoque.
>
> Quer consultar mais algum ingrediente?

A conversão `1 kg → 1000 g` foi feita pelo código (`unidades.py`), e o peso persistiu no SQLite (`pesos_unidade`, `peso_g = "1000.0"` em `TEXT`).

## 4. Observação de instalação: gateway antigo em memória

Na primeira execução logo após `./instalacao/instalar-perfil.sh`, o processo do gateway do Hermes iniciado anteriormente (`--profile default gateway run --quiet --idle-exit`) continuou vivo segurando o servidor MCP da versão 0.2.0 (com apenas 1 ferramenta). Depois de rodar `hermes gateway stop`, a conversa seguinte subiu o servidor 0.3.0 corretamente com as 4 ferramentas.

A causa era o uso de `hermes gateway status 2>/dev/null | grep -q "Running manually"` com `set -o pipefail` no `instalar-perfil.sh` (o `grep -q` encerra o pipe cedo e provoca `SIGPIPE`). O script foi corrigido para capturar a saída antes do `grep -q`.

O `local/` dentro do perfil instalado sobreviveu à reinstalação com `hermes profile install --force`.
