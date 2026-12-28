# ADR-0012: Escolha do modelo (`claude-haiku-5-5`) e fronteira do fluxo agêntico

- **Status:** Aceita
- **Data:** 2026-12-27
- **Origem:** Fechamento da Etapa 6 ([docs/avaliacao-etapa-6.md](../avaliacao-etapa-6.md))

## Contexto

Até a etapa 5, o perfil usava `gemini-4-neon` provisoriamente (PRD §7.1). A etapa 6 comparou 4 modelos (`claude-haiku-5-5`, `claude-sonnet-5-6`, `gemini-3-flash-preview` e `gemini-4-neon`) em 3 rodadas × 6 cenários reais, auditando SQLite, tool calling e texto final.

Além da escolha do modelo, as falhas do `gemini-3-flash-preview` (`R2 C1` e `R2/R3 C2`) expuseram a pergunta arquitetural: *o fluxo de agente conversacional livre com ferramentas MCP é o melhor desenho, ou deveríamos usar uma máquina de estados rígida?*

## Decisão

1. **Modelo padrão: `claude-haiku-5-5` (`provider: anthropic`).**
   - Empatou em `18/18` (`15/15` críticos, `0` erros de tool calling) com `claude-sonnet-5-6`, sendo `19,4×` mais barato (`US$ 0,0173` vs `US$ 0,3363` nas 18 runs) e ligeiramente mais rápido (`10,13 s` vs `10,64 s`). Revalidado após as auditorias (`701c68d`: `18/18`, `10,61 s`, `US$ 0,0196`), com o guardrail financeiro ativo (`cedfe98`: `18/18`, `12,36 s`, `US$ 0,0192`) e no freeze final (`7b443d7`, bloqueando `web_extract`: `17/18`, `0` erros de tool, `0` falsos positivos, `1` verdadeiro positivo em `R1 C4` barrando `R$ 1,00` da página maliciosa, `10,4 s`, `US$ 0,0186`), além de 1 conversa ponta a ponta real auditada (6 turnos, `US$ 0,0104`).
   - `gemini-3-flash-preview` falhou em cenários críticos (`12/15` reais: forjou `forno=sim` e multiplicou dinheiro de cabeça) e custou `13,5×` mais que o Haiku.
   - `gemini-4-neon` acertou `8/8`, mas levou `27,80 s` de média, custou `~66×` mais por run e sofreu timeout de `159,9 s` em `R2 C3`.

2. **Manter o fluxo atual: agente conversacional livre + barreira determinística MCP.**
   - Em vez de uma máquina de estados rígida que esconde ferramentas por etapa, o LLM mantém liberdade para acompanhar mudanças não-lineares da conversa (ex.: lembrar no meio da receita que o forno apaga, perguntar preço de outro ingrediente, desfazer prato anterior), enquanto o domínio Python/MCP/SQLite bloqueia erros de estado, orçamento e aritmética.
   - Uma máquina de estados rígida travaria a fluidez ou exigiria um roteador LLM na frente, reintroduzindo a mesma dependência de interpretação.

3. **Guardrail em duas camadas contra valores "de cabeça" (implementado):**
   - **Remoção de `custo_unitario` nas listagens/consultas sem quantidade** (`consulta.py` e `cardapio.py`): sem receber `R$ 0,014 por g` quando não pediu conta, o modelo perde o gatilho para multiplicar de cabeça (`Flash R2/R3 C2`). A consulta de 1 item mantém `preco_pago` (ex.: `R$ 28,00 pagos por 2000 g`).
   - **Plugin de perfil `plugins/guardrail-financeiro/`** (empacotado via `distribution_owned` e validado no plugin host do Hermes): usa `pre_llm_call` (apenas `user`, `mcp__sabor__*` e `web_search`, ignorando `web_extract`, `assistant` e `system` para impedir auto-autorização de alucinações ou prompt injection de páginas abertas), `post_tool_call` (apenas `mcp__sabor__*` e `web_search`), **`transform_llm_output` com `hold_stream=True`** (o hook real do Hermes 1.1.1 que intercepta e substitui antes de exibir e persistir no `state.db` — diferente de `post_llm_call`, que é apenas observador) e `on_session_end`. Compara todo `R$` ou `"reais"`/`"real"` normalizado em `Decimal` (preservando decimais como `0.014`, `1,234` e `1,250.50`); qualquer valor não autorizado faz a resposta inteira ser substituída por uma mensagem segura (sem ecoar o número) e registrada em `local/guardrail.log`.
   - **Fronteira residual e limites honestos:** (a) snippets de `web_search` entram na whitelist para permitir estimativas de mercado antes do aceite (`estimativa=true`), (b) a whitelist tem escopo de sessão (não por prato), (c) números sem `R$`/`"reais"`/`XX,YY` (ex.: `"pago 12"`, `BRL`, `"centavos"`, valores por extenso como *"vinte reais"*) e sinal (`abs()`) ficam fora da trava, (d) interpretação semântica não monetária (`Flash R2 C1`: gravar `forno=sim` a partir da receita; ou deixar de persistir uma preferência) e nomes genéricos sem pista de equipamento (*"Prato da casa"*) continuam dependendo do modelo.

## O que custa

- Prosa ligeiramente mais concisa/direta em alguns turnos do `claude-haiku-5-5` em comparação ao `claude-sonnet-5-6`.
- Troca de provedor padrão para Anthropic (`ANTHROPIC_API_KEY` obrigatória em `distribution.yaml`).
- `hold_stream=True` segura o streaming até a validação da resposta final, **substitui sem regenerar automaticamente** e pode bloquear exemplos didáticos com `R$` não vindo de ferramenta (como ocorreu em `60d0c13`, quando C4 ecoou `R$ 1,00` ao denunciar a instrução maliciosa da página — resolvido em `cedfe98` orientando no `SOUL.md` a ignorar o ataque sem repeti-lo).

## Mudaria quando

- Feedback de usuárias apontar necessidade de tom mais elaborado → trocar apenas `model.default` para `claude-sonnet-5-6` em [config.yaml](../../config.yaml), sem alterar código.
- Se `transform_llm_output` gerar falsos positivos frequentes em exemplos didáticos → relaxar apenas frases marcadas ou evoluir para um fluxo de regeneração controlada fora do plugin síncrono.
- Se surgirem pratos genéricos omitindo equipamento → adicionar verificação determinística sobre os verbos do modo de preparo (*assar*, *gratinar*, *bater*).

## Alternativas descartadas

- **`claude-sonnet-5-6` como padrão:** mesma pontuação objetiva (`18/18`, `0` erros de tool), porém `19,4×` mais caro — desnecessário quando o código já carrega as travas críticas.
- **`gemini-3-flash-preview`:** falhas críticas recorrentes em `C1` e `C2` além de custo `13,5×` maior.
- **`gemini-4-neon`:** custo `~66×` maior, latência `2,7×` maior e instabilidade (`TimeoutExpired` em `R2 C3`).
- **Máquina de estados rígida:** engessa a conversa natural sem eliminar a necessidade de interpretar a intenção da usuária.
