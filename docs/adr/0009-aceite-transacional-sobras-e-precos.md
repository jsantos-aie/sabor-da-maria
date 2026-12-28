# ADR-0009: Aceite transacional, sobras de pacotes e trava de preço abaixo do mínimo

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD R5–R10 e etapa 4

## Contexto

Na etapa 4 entram o aceite de pratos, a reserva do estoque, o orçamento compartilhado de R$ 80,00, o desfazer e os preços de venda. Quatro escolhas envolvem trade-offs reais:

1. Quando falta ingrediente, o orçamento desconta o **pacote inteiro** (R6), mas o CMV usa apenas a **fração usada**. A sobra do pacote precisa poder ser reaproveitada sem cobrar de novo.
2. Ao desfazer um prato que ela **já comprou**, o dinheiro não volta e o pacote inteiro precisa permanecer disponível sem alterar a planilha original ([ADR-0004](0004-estado-no-sqlite-e-planilha-somente-leitura.md)).
3. Se outro prato já reservou parte da sobra de um pacote comprado pelo Prato A, desfazer o Prato A com `ja_comprou=false` deixaria o banco inconsistente.
4. No `definir_preco`, a Dona Maria pode pedir um preço promocional abaixo do mínimo (R9).

## Decisão

- **Transações `BEGIN IMMEDIATE`:** `aceitar_prato` carrega a planilha uma única vez, reutiliza a mesma instância de `Estado` e conexão `con` ao chamar `analisar_receita` (sem dupla leitura nem 2ª conexão SQLite), verifica o saldo global (R8) e grava prato, reservas, compras e sobras via métodos de repositório em `estado.py`. Um índice único parcial (`status = 'aceito'`) impede aceitar o mesmo prato duas vezes.
- **Tabela `estoque_extra` (em lotes, FIFO puro):** guarda cada sobra de pacote comprado (e pacotes inteiros quando `desfazer_prato(..., ja_comprou=True)`) como um lote próprio ligado a `compra_id`, com `custo_unitario` em `Decimal`. Na leitura (`estoque_extra_disponivel`), reservas ativas são abatidas em FIFO; em `_alocar_estoques`, `EstoqueExtra.abater_fifo` desconta cada lote em memória a cada linha da receita (impedindo dupla alocação quando o mesmo item aparece como `"cogumelo"` e `"cogumelos"`). Quando há peso salvo para item da planilha, `_buscar_extra_correspondente` converte sobra em `g` para receita em `un` (e vice-versa). Ao desfazer uma compra sem efetivá-la, só o lote daquele `compra_id` é removido, sem deriva de custo médio nos lotes anteriores. A planilha `.xlsx` continua intacta.
- **Preferência ≠ bloqueio físico:** `_avaliar_exigencias` chama `estado.buscar_resposta(..., excluir_preferencia=True)`, garantindo que `preferencia/fritura=nao` oriente a busca de receitas sem nunca marcar um prato como `inviavel` fisicamente.
- **Desfazer seguro (inclusive parcial):** `desfazer_prato` recebe `ja_comprou` (`bool`) ou, quando só parte dos itens faltantes foi comprada, `compras_ja_feitas` (lista de ingredientes já comprados; os demais são estornados, retornando `ja_comprou: "parcial"` e `compras_estornadas`). Antes de efetivar qualquer item, verifica o saldo agregado e o intervalo FIFO exato do lote (`lote_em_uso`, impedindo desfazer Prato A quando Prato B consumiu o lote de A e comprou pacote próprio); se houver dependência, recusa (`impedido_por_dependencia`) sem mutação parcial. Com compra efetivada, marca `compras_prato.efetivada = 1` (mantendo o débito no saldo) e transfere a quantidade usada de volta para `estoque_extra`.
- **Preços e trava de prejuízo:** `calcular_precos` devolve o detalhamento por ingrediente (tabela `itens_prato`), o mínimo (`CMV ÷ 0,90`, `ROUND_CEILING`, sem lucro) e os 3 cenários do PRD (20%, 30% e 40%). `definir_preco` recusa preços abaixo do mínimo por padrão (`preco_abaixo_do_minimo`), exigindo `confirmar_prejuizo=True` para persistir. `consultar_cardapio` consolida pratos aceitos, preços, saldo, estoque extra e respostas da cozinha.

## O que custa

- O esquema do SQLite cresce para 7 tabelas (`respostas`, `pesos_unidade`, `estoque_extra`, `pratos`, `reservas_estoque`, `compras_prato` e `itens_prato`) e o servidor MCP passa de 4 para 9 ferramentas.
- Quando ela não sabe o preço do pacote faltante, o agente pode estimar pela web com `estimativa=True` ([ADR-0010](0010-busca-web-medidas-caseiras-e-estimativas.md)), mas o aceite ainda exige tamanho e preço do pacote para calcular o débito no saldo.
- Quando dois pratos compartilham a sobra de uma compra, ela precisa desfazer o dependente antes de desfazer o original (com `ja_comprou=False`).

## Mudaria quando

A Dona Maria preferir proibir preços abaixo do mínimo sem exceção ou controlar lotes separados por data de validade.

## Alternativas descartadas

- **Descartar sobras de pacotes:** cobraria pacotes duplicados de pratos seguintes dentro do saldo de R$ 80,00.
- **Ferramenta separada `marcar_compra_feita`:** adicionaria mais uma ferramenta e mais um passo manual antes de desfazer.
- **Permitir preço abaixo do mínimo sem confirmação:** risco de vender no prejuízo por engano.
