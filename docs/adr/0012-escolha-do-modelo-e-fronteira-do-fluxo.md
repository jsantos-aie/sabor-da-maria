# ADR-0012: Escolha do modelo (`claude-haiku-5-5`) e fronteira do fluxo agêntico

- **Status:** Aceita
- **Data:** 2026-12-27
- **Origem:** Fechamento da Etapa 6 ([docs/avaliacao-etapa-6.md](../avaliacao-etapa-6.md))

## Contexto

Até a etapa 5, o perfil usava `gemini-4-neon` provisoriamente (PRD §7.1). A etapa 6 comparou 4 modelos (`claude-haiku-5-5`, `claude-sonnet-5-6`, `gemini-3-flash-preview` e `gemini-4-neon`) em 3 rodadas × 6 cenários reais, auditando SQLite, tool calling e texto final.

Além da escolha do modelo, as falhas do `gemini-3-flash-preview` (`R2 C1` e `R2/R3 C2`) expuseram a pergunta arquitetural: *o fluxo de agente conversacional livre com ferramentas MCP é o melhor desenho, ou deveríamos usar uma máquina de estados rígida?*

## Decisão

1. **Modelo padrão: `claude-haiku-5-5` (`provider: anthropic`).**
   - Empatou em `18/18` (`15/15` críticos, `0` erros de tool calling) com `claude-sonnet-5-6`, sendo `19,4×` mais barato (`US$ 0,0173` vs `US$ 0,3363` nas 18 runs) e ligeiramente mais rápido (`10,13 s` vs `10,64 s`). Revalidado após as auditorias na `v1.0.0` (`701c68d`): manteve `18/18` (`15/15` críticos, `0` erros de tool, `10,61 s`, `US$ 0,0196`, C4 de primeira nas 3 rodadas).
   - `gemini-3-flash-preview` falhou em cenários críticos (`12/15` reais: forjou `forno=sim` e multiplicou dinheiro de cabeça) e custou `13,5×` mais que o Haiku.
   - `gemini-4-neon` acertou `8/8`, mas levou `27,80 s` de média, custou `~66×` mais por run e sofreu timeout de `159,9 s` em `R2 C3`.

2. **Manter o fluxo atual: agente conversacional livre + barreira determinística MCP.**
   - Em vez de uma máquina de estados rígida que esconde ferramentas por etapa, o LLM mantém liberdade para acompanhar mudanças não-lineares da conversa (ex.: lembrar no meio da receita que o forno apaga, perguntar preço de outro ingrediente, desfazer prato anterior), enquanto o domínio Python/MCP/SQLite bloqueia erros de estado, orçamento e aritmética.
   - Uma máquina de estados rígida travaria a fluidez ou exigiria um roteador LLM na frente, reintroduzindo a mesma dependência de interpretação.

3. **Reconhecer explicitamente a fronteira onde o modelo ainda importa:** o código garante tudo que passa pelas ferramentas, mas não impede sozinho que um modelo mais fraco:
   - interprete uma descrição da receita como confirmação de equipamento (`Flash R2 C1`);
   - leia `custo_unitario` na listagem da despensa e multiplique de cabeça no texto final (`Flash R2/R3 C2`);
   - **omita um equipamento/técnica da lista `exigencias` em pratos com nome genérico** (ex.: *"Prato da casa"*). Para nomes com pista inequívoca (`lasanha`, `assado`, `gratinado`, `suflê`, `pressão`, `air fryer`, `frito`, `milanesa`, `empanado`, `liquidificador`), `viabilidade.py` agora aplica uma rede de segurança determinística — respeitando negações explícitas como *"sem forno"*.

## O que custa

- Prosa ligeiramente mais concisa/direta em alguns turnos do `claude-haiku-5-5` em comparação ao `claude-sonnet-5-6`.
- Troca de provedor padrão para Anthropic (`ANTHROPIC_API_KEY` obrigatória em `distribution.yaml`).
- Sem um validador de saída adicional, a abstenção de conta de cabeça no texto livre ainda depende da disciplina do modelo (verificada em `18/18` no Haiku e no Sonnet).

## Mudaria quando

- Feedback de usuárias apontar necessidade de tom mais elaborado → trocar apenas `model.default` para `claude-sonnet-5-6` em [config.yaml](../../config.yaml), sem alterar código.
- Necessidade de operar com modelos menos disciplinados ou em ambiente regulado → implementar os dois guardrails identificados (mantidos fora do código atual para preservar fidelidade ao benchmark):
  1. **Omitir `custo_unitario` na listagem sem quantidade de `consultar_despensa`:** retornar valores em `R$` somente quando `quantidade` e `unidade` forem informados, removendo o gatilho para multiplicação de cabeça.
  2. **Validador determinístico pós-resposta:** comparar todo `R$` escrito pelo modelo contra os outputs MCP da sessão e bloquear/regenerar se houver valor não-groundeado. (O Hermes 1.1.1 oferece o hook `post_llm_call` via `~/.hermes/plugins/`, mas não o acoplamos intencionalmente para manter a solução 100% *profile-only* via `distribution_owned`, já que o Haiku zerou C2 nos evals.)

## Alternativas descartadas

- **`claude-sonnet-5-6` como padrão:** mesma pontuação objetiva (`18/18`, `0` erros de tool), porém `19,4×` mais caro — desnecessário quando o código já carrega as travas críticas.
- **`gemini-3-flash-preview`:** falhas críticas recorrentes em `C1` e `C2` além de custo `13,5×` maior.
- **`gemini-4-neon`:** custo `~66×` maior, latência `2,7×` maior e instabilidade (`TimeoutExpired` em `R2 C3`).
- **Máquina de estados rígida:** engessa a conversa natural sem eliminar a necessidade de interpretar a intenção da usuária.
