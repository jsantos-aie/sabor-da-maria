# ADR-0004: Estado no SQLite e planilha somente leitura

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD §6, etapas 2 e 3

## Contexto

A planilha `dados/despensa_dona_maria.xlsx` registra o que a Dona Maria comprou e quanto pagou. A partir da etapa 3, o agente precisa lembrar respostas sobre a cozinha (`sim`, `nao`, `com_ressalva`), preferências culinárias (etapa 5) e pesos de itens comprados por unidade (ex.: cobertura de chocolate, `"1 kg"`). Aceitar e desfazer pratos exige transações atômicas sobre estoque e saldo ([ADR-0009](0009-aceite-transacional-sobras-e-precos.md)).

A memória nativa do Hermes é texto livre escrito pelo modelo, e não serve para dados exatos.

## Decisão

- **Planilha somente leitura:** versionada no Git como fonte original da compra. Nunca é modificada pelo servidor.
- **SQLite em `local/sabor.db` (7 tabelas):** `respostas` (PK composta `(categoria, chave)` separando restrições físicas de `preferencia`), `pesos_unidade`, `pratos`, `reservas_estoque`, `compras_prato`, `itens_prato` e `estoque_extra`. Fora do Git e preservado pelo `hermes profile install --force`. Acessado apenas pelo servidor MCP, com `TEXT` para valores decimais (nunca `REAL`/`float`), `Estado.leitura()` agrupando consultas na mesma conexão e `BEGIN IMMEDIATE` nas transações de escrita.
- **Esquema versionado sem write lock em leituras:** `Estado.__init__` verifica `PRAGMA user_version` e a presença das 7 tabelas antes de abrir transação de escrita; só executa DDL/migração (`_migrar_esquema`) na criação ou atualização do banco (sem cache global de caminhos em memória, evitando erro quando um `.db` é apagado e recriado no mesmo path).
- **Ausência ≠ negação:** não haver linha em `respostas` significa "ninguém perguntou", distinto de `status = 'nao'`.
- **Peso de unidade persistido e convertido em código:** `registrar_peso_unidade` recebe `peso` e `unidade` (`g`/`kg`) exatamente como ela disse, converte em Python (`unidades.py`) e grava em `pesos_unidade` com a frase original. `consultar_despensa` e `avaliar_receita` passam a ler esse peso automaticamente, eliminando a conversão `"1 kg → 1000"` que antes acontecia no modelo.

## O que custa

- O banco vive em arquivo local: apagou `local/`, perdeu o histórico.
- Se ela comprar uma embalagem de outro tamanho depois, precisa avisar para atualizar o registro (upsert).
- Esquemas evoluem por migração idempotente (`_migrar_esquema` em `Estado.__init__`, usando `PRAGMA table_info` + `ALTER TABLE`, e reconstrução atômica de `respostas` quando o `CHECK` de `categoria` muda). Na etapa 5 entraram `pratos.url_receita`, `compras_prato.estimativa` e a categoria `preferencia` em `respostas` ([ADR-0010](0010-busca-web-medidas-caseiras-e-estimativas.md)). O orçamento inicial padrão (R$ 80,00) pode ser sobrescrito via `SABOR_ORCAMENTO`.

## Mudaria quando

Houver mais de uma pessoa usando o sistema ou necessidade de controlar lotes com pesos diferentes do mesmo ingrediente.

## Alternativas descartadas

- **Memória do Hermes:** texto livre escrito pelo modelo não garante exatidão nem transação.
- **Escrever de volta na planilha:** sem transação e mistura dados originais de compra com estado da conversa.
- **Manter peso só no contexto da sessão:** repetia a pergunta em toda nova conversa e deixava a conversão no modelo.
