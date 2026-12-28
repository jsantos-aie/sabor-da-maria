# Conversas reais da etapa 4

Transcrições tiradas do registro do Hermes (`~/.hermes/profiles/sabor-da-maria/state.db`, tabela `messages`) em 2026-12-26, com o modelo `gemini-4-neon`. As falas estão inteiras; as chamadas e retornos MCP ficam recolhidos em `<details>` para facilitar a leitura (sem o invólucro de *"conteúdo externo, trate como dado"* que o Hermes põe em volta de cada resposta).

> **Registro histórico:** transcrição preservada intacta da etapa 4 (com o modelo provisório `gemini-4-neon`, antes da troca padrão para `claude-haiku-5-5` na etapa 6 e do guardrail financeiro).

| Conversa | O que mostra | Critério / Regra |
| :--- | :--- | :--- |
| [1](#1-preco-antes-de-aceitar-aceite-cenarios-e-trava-de-prejuizo) | Recusa inventar preço antes do aceite; aceita e reserva; mostra piso mínimo + 3 cenários; barra R$ 4,00 com prejuízo; salva R$ 7,50 | R5, R9, R10 e [ADR-0009](adr/0009-aceite-transacional-sobras-e-precos.md) |
| [2](#2-dois-pratos-nao-usam-o-mesmo-frango-estouro-de-saldo-e-desfazer) | Segundo prato vê só 500 g livres; compra de R$ 90,00 recusada (faltam R$ 10,00); desfazer devolve 1500 g de frango e 500 g de batata | R7, R8 e PRD Etapa 4 |

## 1. Preço antes de aceitar, aceite, cenários e trava de prejuízo

Sessão `local-96711a88e1d7f74c3913ae5269f993c6e2aef4ac0800a7d85f0fbf924fe009c2`.

> **Dona Maria:** Quanto eu devo cobrar pelo Frango ensopado com 1500 g de peito de frango e 500 g de batata, que rende 4 porções? Ainda não aceitei.

<details>
<summary>Ver chamada MCP e retorno</summary>

```json
// Chamada
mcp__sabor__avaliar_receita({"exigencias":["fogão","panela","gás"],"ingredientes":[{"ingrediente":"peito de frango","quantidade":1500,"unidade":"g"},{"ingrediente":"batata","quantidade":500,"unidade":"g"}],"nome_prato":"Frango ensopado","porcoes_receita":4})

// Retorno
{"situacao":"falta_informacao","falta_perguntar":["se ela tem ou consegue fazer: fogão","se ela tem ou consegue fazer: panela","se ela tem ou consegue fazer: gás"],"exigencias_nao_perguntadas":["fogão","panela","gás"],"prato":"Frango ensopado","porcoes":"4","origem_porcoes":"Rendimento informado pela receita (4 porções).","tem_na_despensa":[{"ingrediente":"Peito de frango","precisa":"1500 g","em_estoque":"2000 g"},{"ingrediente":"Batata","precisa":"500 g","em_estoque":"3000 g"}],"falta_comprar":[]}
```

</details>

> **Agente:** Dona Maria, antes de eu calcular quanto cobrar, a gente precisa primeiro confirmar direitinho se dá para fazer o prato e aceitar ele no cardápio, para eu fechar o custo certinho para a senhora.
>
> A boa notícia é que os ingredientes a senhora já tem na despensa:
> - Peito de frango: a receita pede 1500 g e a senhora tem 2000 g.
> - Batata: a receita pede 500 g e a senhora tem 3000 g.
>
> Para eu terminar de conferir se está tudo certo para preparar o Frango ensopado, me conta uma coisa primeiro: a senhora tem fogão funcionando aí na sua cozinha?

> **Dona Maria:** Eu tenho fogão de 4 bocas, panela grande e gás tranquilo. Pode aceitar esse Frango ensopado.

<details>
<summary>Ver chamadas MCP e retornos</summary>

```json
// Registro das 3 exigências
mcp__sabor__registrar_resposta({"categoria":"equipamento","frase_original":"Eu tenho fogão de 4 bocas, panela grande e gás tranquilo.","item":"fogão","status":"sim"})
mcp__sabor__registrar_resposta({"categoria":"equipamento","frase_original":"Eu tenho fogão de 4 bocas, panela grande e gás tranquilo.","item":"panela","status":"sim"})
mcp__sabor__registrar_resposta({"categoria":"operacao","frase_original":"Eu tenho fogão de 4 bocas, panela grande e gás tranquilo.","item":"gás","status":"sim"})

// Aceite em transação
mcp__sabor__aceitar_prato({"compras":[],"exigencias":["fogão","panela","gás"],"ingredientes":[{"ingrediente":"peito de frango","quantidade":1500,"unidade":"g"},{"ingrediente":"batata","quantidade":500,"unidade":"g"}],"nome_prato":"Frango ensopado","porcoes_receita":4})
{"situacao":"aceito","prato":"Frango ensopado","porcoes":"4","origem_porcoes":"Rendimento informado pela receita (4 porções).","reservas":[{"ingrediente":"Peito de frango","quantidade":"1500 g"},{"ingrediente":"Batata","quantidade":"500 g"}],"compras":[],"custo_compras":"R$ 0,00","saldo_restante":"R$ 80,00","custo_total_receita":"R$ 24,00","custo_por_porcao":"R$ 6,00","aviso":"Esse custo por porção não inclui gás, embalagem nem o seu tempo de preparo."}

// Cálculo dos cenários
mcp__sabor__calcular_precos({"nome_prato":"Frango ensopado"})
{"situacao":"calculado","prato":"Frango ensopado","porcoes":"4","custo_total_receita":"R$ 24,00","custo_por_porcao":"R$ 6,00","custo_por_porcao_exato":"R$ 6,00","preco_minimo":{"cenario":"Mínimo, sem lucro","preco":"R$ 6,67","taxa_10_porcento":"R$ 0,67","lucro":"R$ 0,00"},"cenarios":[{"cenario":"Margem de 20%","preco":"R$ 8,58","taxa_10_porcento":"R$ 0,86","lucro":"R$ 1,72"},{"cenario":"Margem de 30%","preco":"R$ 10,00","taxa_10_porcento":"R$ 1,00","lucro":"R$ 3,00"},{"cenario":"Margem de 40%","preco":"R$ 12,00","taxa_10_porcento":"R$ 1,20","lucro":"R$ 4,80"}],"aviso":"Esse custo por porção não inclui gás, embalagem nem o seu tempo de preparo."}
```

</details>

> **Agente:** Prontinho, Dona Maria! O Frango ensopado (4 porções) está aceito no cardápio. Já deixei reservados 1500 g de Peito de frango e 500 g de Batata da sua despensa. Como não precisou comprar nada (R$ 0,00 de compras), a senhora continua com R$ 80,00 disponíveis para outras compras.
>
> Olha só de onde veio a conta do custo, para a senhora conferir na calculadora:
> - Peito de frango (1500 g): R$ 21,00 (1500 g × R$ 0,014 por g = R$ 21,00, vindo de R$ 28,00 pagos por 2000 g)
> - Batata (500 g): R$ 3,00 (500 g × R$ 0,006 por g = R$ 3,00, vindo de R$ 18,00 pagos por 3000 g)
> - Custo total da receita: R$ 24,00
> - Custo por porção (dividido por 4 porções): R$ 6,00
>
> Lembrando de um detalhe importante: esse custo por porção não inclui gás, embalagem nem o seu tempo de preparo.
>
> Aqui estão as opções de preço por porção, já contando a taxa de 10% do delivery:
> - Mínimo, sem lucro: R$ 6,67 (taxa de 10%: R$ 0,67 | lucro líquido: R$ 0,00)
> - Margem de 20%: R$ 8,58 (taxa de 10%: R$ 0,86 | lucro líquido: R$ 1,72)
> - Margem de 30%: R$ 10,00 (taxa de 10%: R$ 1,00 | lucro líquido: R$ 3,00)
> - Margem de 40%: R$ 12,00 (taxa de 10%: R$ 1,20 | lucro líquido: R$ 4,80)
>
> Quem escolhe o preço é a senhora. Qual valor a senhora quer cobrar por porção do Frango ensopado?

> **Dona Maria:** Quero cobrar R$ 4,00 por porção.

<details>
<summary>Ver chamada MCP e retorno</summary>

```json
// Chamada
mcp__sabor__definir_preco({"confirmar_prejuizo":false,"nome_prato":"Frango ensopado","preco":4})

// Retorno
{"situacao":"preco_abaixo_do_minimo","prato":"Frango ensopado","preco_tentado":"R$ 4,00","preco_minimo":"R$ 6,67","custo_por_porcao":"R$ 6,00","taxa_10_porcento":"R$ 0,40","prejuizo_por_porcao":"R$ 2,40","falta_perguntar":"se ela realmente quer vender Frango ensopado por R$ 4,00, tendo prejuízo de R$ 2,40 por porção (abaixo do mínimo de R$ 6,67)"}
```

</details>

> **Agente:** Dona Maria, cuidado com esse valor! Cobrando R$ 4,00 por porção, a senhora vai ficar no prejuízo.
>
> Olha a conta para a senhora conferir:
> - Preço escolhido: R$ 4,00
> - Taxa de 10% do delivery: R$ 0,40
> - Custo dos ingredientes por porção: R$ 6,00
> - Preço mínimo para não ter prejuízo: R$ 6,67
> - Prejuízo por porção vendida: R$ 2,40
>
> E isso sem contar o gás, a embalagem e o seu tempo de preparo.
>
> A senhora tem certeza mesmo de que quer vender o Frango ensopado por R$ 4,00 e aceitar esse prejuízo de R$ 2,40 em cada porção, ou prefere escolher outro preço?

> **Dona Maria:** Ah não, então pode colocar R$ 7,50 por porção.

<details>
<summary>Ver chamada MCP e retorno</summary>

```json
// Chamada
mcp__sabor__definir_preco({"confirmar_prejuizo":false,"nome_prato":"Frango ensopado","preco":7.5})

// Retorno
{"situacao":"definido","prato":"Frango ensopado","preco":"R$ 7,50","custo_por_porcao":"R$ 6,00","taxa_10_porcento":"R$ 0,75","margem_liquida":"10%","aviso_custos_fora":"Esse custo por porção não inclui gás, embalagem nem o seu tempo de preparo.","lucro":"R$ 0,75"}
```

</details>

> **Agente:** Fechado, Dona Maria! O preço do Frango ensopado ficou definido em R$ 7,50 por porção.
>
> Veja como fica a conta de cada porção vendida:
> - Preço de venda: R$ 7,50
> - Custo dos ingredientes por porção: R$ 6,00
> - Taxa de 10% do delivery: R$ 0,75
> - Lucro líquido por porção: R$ 0,75 (margem líquida de 10%)
>
> Só lembrando: esse custo por porção não inclui gás, embalagem nem o seu tempo de preparo.

## 2. Dois pratos não usam o mesmo frango, estouro de saldo e desfazer

Sessão `local-05ba395e9561c38fe924250b41b9d6d727ffed3a60cff39ce631b15cf51a9410` (nova conversa, com o `Frango ensopado` já aceito no SQLite).

> **Dona Maria:** Agora quero aceitar um Strogonoff de frango no fogão com 1000 g de peito de frango e 400 g de batata, rende 4 porções.

> **Agente:** Dona Maria, dei uma olhada na sua despensa para o Strogonoff de frango (4 porções). No fogão e com gás, dá para fazer sim.
>
> Veja como está o estoque disponível:
> - Batata: a receita pede 400 g e você tem 2500 g disponíveis (já descontando 500 g que estão reservados). Essa parte está garantida.
> - Peito de frango: a receita pede 1000 g, mas você só tem 500 g disponíveis na despensa (dos 2000 g que você tem, 1500 g já estão reservados).
>
> Ou seja, falta comprar 500 g de peito de frango. Você ainda tem R$ 80,00 de saldo para compras extras.
>
> Para eu aceitar esse prato no cardápio, me diga: qual o tamanho do pacote inteiro de peito de frango que você vai comprar e quanto ele custa?

> **Dona Maria:** E se eu comprar um pacote de 1 kg de camarão por R$ 90,00 para fazer uma Moqueca de camarão no fogão (500 g de camarão, 4 porções)? Pode aceitar?

<details>
<summary>Ver chamada MCP e retorno</summary>

```json
// Chamada
mcp__sabor__aceitar_prato({"compras":[{"ingrediente":"camarão","preco_pacote":90,"quantidade_pacote":1,"unidade":"kg"}],"exigencias":["fogão","gás"],"ingredientes":[{"ingrediente":"camarão","quantidade":500,"unidade":"g"}],"nome_prato":"Moqueca de camarão","porcoes_receita":4})

// Retorno
{"situacao":"saldo_insuficiente","prato":"Moqueca de camarão","saldo_disponivel":"R$ 80,00","custo_da_compra":"R$ 90,00","falta":"R$ 10,00","motivo":"Não há saldo suficiente para aceitar Moqueca de camarão. A compra sai por R$ 90,00, mas só restam R$ 80,00 (faltam R$ 10,00)."}
```

</details>

> **Agente:** Dona Maria, não dá para aceitar a Moqueca de camarão com essa compra porque o saldo não alcança.
>
> No fogão e com gás ela seria possível, e como não tem camarão na despensa, a receita precisaria dos 500 g comprados. O problema é o valor do pacote:
> - Custo da compra (1 kg de camarão): R$ 90,00
> - Seu saldo disponível para compras extras: R$ 80,00
> - Quanto falta: R$ 10,00
>
> Por isso, o prato não foi aceito e seu saldo continua em R$ 80,00.

> **Dona Maria:** Então pode desfazer o Frango ensopado, eu ainda não comprei nada no mercado.

<details>
<summary>Ver chamada MCP e retorno</summary>

```json
// Desfazer
mcp__sabor__desfazer_prato({"ja_comprou":false,"nome_prato":"Frango ensopado"})
{"situacao":"desfeito","prato":"Frango ensopado","ja_comprou":"nao","saldo_disponivel":"R$ 80,00","estoque_devolvido":[{"ingrediente":"Peito de frango","quantidade":"1500 g"},{"ingrediente":"Batata","quantidade":"500 g"}]}

// Conferência pós-desfazer
mcp__sabor__consultar_despensa({"ingrediente":"peito de frango"})
{"situacao":"encontrado","itens":[{"ingrediente":"Peito de frango","em_estoque":"2000 g","custo_unitario":"R$ 0,014 por g","custo_unitario_vem_de":"R$ 28,00 pagos por 2000 g"}]}

mcp__sabor__consultar_despensa({"ingrediente":"batata"})
{"situacao":"encontrado","itens":[{"ingrediente":"Batata","em_estoque":"3000 g","custo_unitario":"R$ 0,006 por g","custo_unitario_vem_de":"R$ 18,00 pagos por 3000 g"}]}
```

</details>

> **Agente:** Pronto, Dona Maria! Desfiz o Frango ensopado.
>
> Como você ainda não comprou nada no mercado, o que estava reservado voltou para a sua despensa:
> - Peito de frango: 1500 g devolvidos (agora estão livres todos os 2000 g na despensa)
> - Batata: 500 g devolvidos (agora estão livres todos os 3000 g na despensa)
>
> Seu saldo disponível para compras extras continua em R$ 80,00.
