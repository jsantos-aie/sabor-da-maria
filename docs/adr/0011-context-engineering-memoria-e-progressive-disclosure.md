# ADR-0011: Context Engineering, memória em 3 camadas e progressive disclosure

- **Status:** Aceita
- **Data:** 2026-12-27
- **Origem:** revisão de arquitetura antes da etapa 6 (alinhamento com os requisitos de context files, tools/MCP, memória e skills)

## Contexto

Com a etapa 5 concluída, o agente passou a combinar instruções de domínio (`SOUL.md`), 9 ferramentas MCP próprias e 2 ferramentas web nativas (`web_search` e `web_extract`). Era preciso formalizar:

1. quanto contexto fixo entra em toda chamada ao modelo;
2. onde se aplica *progressive disclosure* (revelação progressiva de informação);
3. como a memória se divide entre curto, médio e longo prazo;
4. por que `skills` e `tool_search` do Hermes continuam desligados.

## Decisão

### 1. Orçamento fixo enxuto (medido no `state.db` da VPS)

| Camada | O que entra sempre | Tamanho medido |
| :--- | :--- | :--- |
| Context file (`SOUL.md`) | Persona, tom, regras invioláveis e fluxos do domínio único (59 linhas) | 7,5 KB (~1,7k tokens) |
| Tools / MCP (`sabor` + `web`) | 11 esquemas planos (9 de `sabor` + `web_search` + `web_extract`) | 12,5 KB (~3,0k tokens) |
| Skills padrão do Hermes | Nenhuma (`skills` fora de `platform_toolsets.cli`) | 0 bytes |
| Memória nativa (`memories/`) | Nenhuma (`memory` fora de `platform_toolsets.cli`) | 0 bytes |

Total fixo por turno: **~4,7k tokens**, sem ruído das ~12 categorias de skills genéricas semeadas pelo Hermes (`apple`, `devops`, `email`, `social-media`, etc.).

### 2. Dados sob demanda (não *progressive disclosure* de instruções/ferramentas)

Com franqueza terminológica: **não** implementamos carregamento progressivo de instruções (`SKILL.md`) nem de esquemas de ferramentas (`tool_search`), pois ambos foram desligados intencionalmente (seção 4). O que fazemos é manter o prompt fixo enxuto e carregar **dados variáveis sob demanda via ferramentas**:

- **Planilha da despensa (37 itens):** 0 bytes no prompt base; lida sob demanda via `consultar_despensa` (item único quando possível, lista inteira só ao sugerir receitas ou consultar o saldo, omitindo `custo_unitario` para economizar tokens e remover gatilho de conta de cabeça).
- **Busca web em 2 estágios:** snippets leves via `web_search` → conteúdo completo via `web_extract` apenas das páginas candidatas escolhidas.
- **Financeiro e resumo sob demanda:** `calcular_precos` e `consultar_cardapio` só entram no contexto quando o prato já foi aceito ou a Dona Maria pede o resumo.
- **Estado da cozinha sem repetição:** `cozinha_ja_registrada` e `preferencias` aparecem somente ao listar a despensa ou quando `avaliar_receita` devolve `falta_informacao`.

### 3. Memória em 3 horizontes

| Horizonte | Onde mora | O que guarda | Por que fica aí |
| :--- | :--- | :--- | :--- |
| **Curto prazo** *(sessão/turno)* | Janela de mensagens e compressão explícita do Hermes (`proactive_prune_tokens: 40000`, `threshold_tokens: 60000`, `tail_mode: lean`) | Fio da conversa, candidatas vindas da web e perguntas ainda não confirmadas | Efêmero: rascunhos não poluem o banco |
| **Médio prazo** *(operacional)* | SQLite (`local/sabor.db`: `pratos`, `reservas_estoque`, `compras_prato`, `itens_prato`, `estoque_extra`) | Cardápio em construção, saldo dos R$ 80,00, reservas, sobras e preços | Precisa ser exato e transacional (`BEGIN IMMEDIATE`) |
| **Longo prazo** *(perfil + referência + auditoria)* | SQLite (`respostas` com cozinha e `preferencia`, `pesos_unidade`), planilha somente leitura (`dados/despensa_dona_maria.xlsx`) e `state.db` do Hermes | Restrições, preferências pessoais, pesos por unidade, preços pagos originais e log auditável | Sobrevive a novas sessões e reinstalações ([ADR-0004](0004-estado-no-sqlite-e-planilha-somente-leitura.md)) |

### 4. `tool_search: off` e `skills` desligados intencionalmente

Em um domínio único com 11 ferramentas e ~4,7k tokens fixos, o ganho de esconder ferramentas (`tool_search: on`) ou quebrar o `SOUL.md` em skills (`skill_view`) seria pequeno (< 2k tokens), enquanto o custo é real: latência extra (ida e volta adicional por etapa) e risco de o modelo **pular uma regra crítica** por esquecer de abrir a skill correspondente.

### 5. Política explícita de janela e compressão (`config.yaml`)

Sem teto absoluto, o Hermes 1.1.1 aplica um piso de `0.75` para modelos com janela `< 512k` — no `claude-haiku-5-5` (200k), a compressão só dispararia em **150k tokens**, expondo sessões longas a *context rot*. Com base na conversa ponta a ponta real de 6 turnos (`~26k` tokens), configuramos explicitamente no [config.yaml](../../config.yaml):

- **Abaixo de 40k tokens:** zero poda e zero compressão, preservando 100% do Prompt Caching em sessões típicas.
- **`proactive_prune_tokens: 40000`:** poda determinística **sem LLM** de retornos antigos de ferramenta maiores que 8.000 caracteres — mira páginas grandes de `web_extract` sem tocar payloads curtos do MCP nem correr risco de resumo distorcer valores.
- **`threshold_tokens: 60000` com `tail_mode: "lean"` e `protect_last_n: 20`:** teto absoluto de compressão para sessões maratona, mantendo as últimas 20 mensagens intactas.

**Interação com `guardrail-financeiro`:** durante a sessão ativa, os valores autorizados ficam acumulados em memória (`_autorizados_por_sessao`), sobrevivendo à compactação do histórico. Em uma sessão reaberta após compactação, basta chamar `consultar_cardapio` novamente para reautorizar os valores já salvos no SQLite.

## O que custa

- Regras de busca, viabilidade e precificação ficam sempre presentes no `SOUL.md` (mesmo em um turno simples de consulta).
- Todos os 11 esquemas de ferramenta são enviados em toda chamada ao modelo.
- O avaliador não vê arquivos `SKILL.md` customizados — a justificativa dessa ausência está registrada aqui.

## Mudaria quando

- O agente passar a cobrir múltiplos domínios (ex.: atendimento ao cliente, gestão de pedidos, marketing).
- O `SOUL.md` ultrapassar ~150–200 linhas ou o conjunto ativo passar de ~25 ferramentas — nesse ponto compensa rodar `hermes skills opt-out` para silenciar skills genéricas, criar skills próprias por domínio e ligar `tool_search`.

## Alternativas descartadas

- **Ligar `skills` padrão do Hermes sem `opt-out`:** poluiria o contexto com habilidades irrelevantes (`apple`, `devops`, `email`) e aumentaria a superfície de erro.
- **Quebrar o `SOUL.md` (59 linhas) em 3 skills agora:** economizaria poucos tokens e criaria risco de o modelo ignorar uma trava crítica por não chamar `skill_view`.
- **Ligar `tool_search: on` para 11 ferramentas:** acrescenta chamadas `tool_describe`/`tool_call` extras sem benefício real de contexto.
- **Despejar planilha ou estado em context file estático (`USER.md` / `AGENTS.md`):** desperdiçaria tokens em toda chamada e quebraria a exatidão transacional do SQLite.
