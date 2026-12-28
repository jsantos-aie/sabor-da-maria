# ADR-0010: Busca web controlada, medidas caseiras e estimativas de preço

- **Status:** Aceita
- **Data:** 2026-12-27
- **Origem:** PRD etapa 5

## Contexto

Na etapa 5 o agente passa a buscar receitas reais na internet a partir do que a Dona Maria já tem na despensa. Isso traz três problemas novos:

1. **Superfície de ataque e prompt injection:** páginas externas podem conter instruções maliciosas; ao mesmo tempo, o agente precisa apenas buscar e ler texto de receitas — não executar comandos nem clicar em sites.
2. **Medidas caseiras e `"a gosto"`:** receitas brasileiras na web raramente usam gramas e mililitros (trazem *xícara*, *colher de sopa*, *dente*, *pitada*, *"a gosto"*). Deixar o modelo converter de cabeça violaria o [ADR-0001](0001-o-modelo-conversa-o-codigo-decide.md).
3. **Rastreabilidade de origem:** pratos sugeridos precisam guardar o link original, e preços pesquisados na internet não têm a mesma confiança de um preço informado pela própria Dona Maria no mercado.

## Decisão

1. **Reabrir apenas `web` no Hermes (`platform_toolsets.cli: [sabor, web]`):** ativa somente busca (`web_search`) e extração de texto (`web_extract`). `terminal`, `file`, `code_execution`, `browser`, `computer_use`, `memory`, `delegation` e `cronjob` continuam desligados. O script `instalacao/conferir-perfil.sh` passa a exigir `web` ligado e falhar se qualquer outro toolset nativo aparecer (além de checar o preflight MCP e o plugin `guardrail-financeiro`).
2. **Tabela determinística de medidas caseiras em `servidor/sabor/medidas.py`:** integrada diretamente em `consultar_despensa`, `avaliar_receita` e `aceitar_prato`.
   - Volume (`xícara`, `copo`, `colher de sopa/sobremesa/chá/café`) vira `ml` para líquidos ou `g` com tabela de densidades terminantes em `Decimal`.
   - Discretas (`pitada`, `dente`, `maço`, `ramo`, `folha`, `punhado`, `fio`) e `"a gosto"` viram quantidades padrão declaradas em uma frase pronta (`conversoes_medidas` / `conversao_medida_caseira`).
   - Preserva R2: itens comprados por unidade (`un`) continuam recusando conversão por `"a gosto"` ou sem peso informado pela Dona Maria.
3. **`url_receita`, `estimativa` e `preferencia` no SQLite com migração idempotente:**
   - `pratos.url_receita` (opcional, validado para `http://`/`https://` quando informado) é exibido em `avaliar_receita`, `aceitar_prato`, `calcular_precos` e `consultar_cardapio`.
   - `compras_prato.estimativa` (`0`/`1`, padrão `0`) vem do campo `estimativa: bool` em `CompraIngrediente` e sai sempre em texto pronto (`"estimado pela web (confirmar no mercado)"` + `aviso_estimativa`).
   - A tabela `respostas` ganhou a categoria `preferencia` (ex.: *"não gosto de fazer fritura"*), e `consultar_despensa` (modo lista), `avaliar_receita` (quando `falta_informacao`) e `consultar_cardapio` expõem `cozinha_ja_registrada` / `preferencias` para o agente reutilizar rótulos e não repetir perguntas entre pratos e sessões.
   - `Estado.__init__` executa `_migrar_esquema` idempotente (`PRAGMA table_info` + `ALTER TABLE`, e reconstrução segura de `respostas` para bancos antigos sem `'preferencia'`).

## O que custa

- Páginas que dependem exclusivamente de JavaScript pesado não abrem sem `browser` (fallback: buscar outra fonte da mesma receita).
- Conversões por tabela padrão (ex.: xícara de farinha = 120 g, sal `"a gosto"` = 3 g) são aproximações declaradas — não substituem uma balança.
- Com `web` ligado, páginas externas entram no contexto do modelo; a proteção contra prompt injection combina a camada de ferramentas restritas, o envelope `<untrusted_tool_result>` do Hermes, o bloqueio de `web_extract` no plugin `guardrail-financeiro` (valores de páginas abertas nunca entram na whitelist; apenas `web_search` fica permitido para estimativas de mercado marcadas com `estimativa=true`) e as instruções no `SOUL.md` (validada em rodadas repetidas na etapa 6 com fixture real de prompt injection, ver [avaliacao-etapa-6.md](../avaliacao-etapa-6.md)).

## Mudaria quando

- Sites de receita essenciais exigirem renderização JavaScript que `web_extract` não consiga ler.
- Novas rodadas de avaliação ou o uso real mostrarem erro recorrente do modelo ao passar medidas caseiras ou ao marcar `estimativa=true`.

## Alternativas descartadas

- **Reabrir `browser` junto com `web`:** amplia a superfície de ataque e exige Chromium na máquina sem ganho comprovado para receitas comuns.
- **Criar uma ferramenta MCP separada `converter_medida`:** adicionaria ida e volta extra e dependeria de o modelo lembrar de chamá-la antes de `avaliar_receita`.
- **Deixar a conversão caseira no prompt:** contraria o [ADR-0001](0001-o-modelo-conversa-o-codigo-decide.md) e impede auditoria determinística do custo.
- **Exigir `url_receita` obrigatório:** impediria avaliar receitas passadas de boca ou anotadas em caderno pela Dona Maria.
