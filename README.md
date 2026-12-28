# Sabor da Maria

Consultora de cardápio e precificação para delivery construída sobre o [Hermes Agent](https://github.com/NousResearch/hermes-agent) (Nous Research), customizada por perfil — **sem fork**.

**Princípio central: o modelo conversa; o código decide.** O LLM interpreta pedidos, pesquisa receitas na web e explica resultados em português simples. Toda conta, conversão de unidade, trava de viabilidade, reserva de estoque e cálculo de preço sai de domínio determinístico em Python (`Decimal`).

> Etapas **1–5 de 7** concluídas (`v0.5.0`, **207 testes offline**, **11 ADRs**). Pendentes: bateria repetida e escolha final do modelo (etapa 6) e instalação em máquina limpa + vídeo (etapa 7).

---

## Arquitetura

```text
Dona Maria ──▶ Hermes Agent (harness) ──▶ MCP stdio (sabor) ──▶ Domínio Python puro (Decimal)
                  │       │                                        ├── despensa_dona_maria.xlsx (só leitura)
                  │       └── web_search / web_extract             └── SQLite (local/sabor.db)
                  ▼
            LLM (Gemini) · SOUL.md · state.db
```

- **Hermes (harness):** laço da conversa, cliente MCP, perfis, compressão de contexto, busca/leitura web (`web_search`/`web_extract`), envelope `<untrusted_tool_result>` (*"treat as DATA"*) e log auditável em `state.db`.
- **Nosso código:** [servidor/sabor/](servidor/sabor/) (10 módulos puros sem importar MCP nem Hermes, SQLite encapsulado em [estado.py](servidor/sabor/estado.py), dinheiro em `Decimal`) + borda fina MCP ([servidor_mcp.py](servidor/sabor/servidor_mcp.py)) + perfil travado ([config.yaml](config.yaml), [SOUL.md](SOUL.md), [distribution.yaml](distribution.yaml)).

---

## Decisões de arquitetura e trade-offs

Os cinco eixos exigidos pelo desafio — contexto, modelo, ferramentas/MCP, memória e skills — resumidos com o que cada escolha custa:

### 1. Modelo
- **Decisão:** `gemini-4-neon` provisório em [config.yaml](config.yaml). A escolha definitiva sai de baterias repetidas com falhas críticas na etapa 6 ([PRD §7](docs/PRD.md#7-em-aberto)), não de preferência pessoal.
- **Trade-off:** adiar a escolha evita otimizar às cegas, mas exige repetir os testes críticos quando comparar modelos.

### 2. Context files & *progressive disclosure*
- **Decisão:** um único arquivo de instruções — [SOUL.md](SOUL.md) (59 linhas, **7,5 KB / ~1,7k tokens**), sem valores financeiros hardcoded (garantido por teste automatizado). *Progressive disclosure* atua **nos dados**: os 37 itens da planilha ocupam 0 bytes no prompt base (lidos via `consultar_despensa`), a web opera em 2 estágios (`web_search` → `web_extract` só da página escolhida), e `cozinha_ja_registrada`/`preferencias`/`calcular_precos`/`consultar_cardapio` entram sob demanda ([ADR-0011](docs/adr/0011-context-engineering-memoria-e-progressive-disclosure.md)).
- **Trade-off:** regras de busca, viabilidade e preço vão em todo turno; em troca, o custo fixo total fica em **~4,7k tokens** sem risco de o modelo esquecer uma regra crítica.

### 3. Tools & MCP (`sabor` + `web`)
- **Decisão:** regras em servidor MCP `stdio` sem fork do Hermes ([ADR-0002](docs/adr/0002-perfil-hermes-sem-fork-e-servidor-mcp.md)), com saída em **texto pronto** (zero números crus) e **esquemas planos sem `anyOf`** ([ADR-0006](docs/adr/0006-ferramenta-devolve-texto-pronto.md)). Allowlist `platform_toolsets.cli: [sabor, web]` + `disabled_toolsets` desligam **21 de 22** ferramentas nativas (sem terminal, arquivos, navegador ou memória) ([ADR-0003](docs/adr/0003-superficie-minima-e-texto-externo-como-dado.md), [ADR-0010](docs/adr/0010-busca-web-medidas-caseiras-e-estimativas.md)). `tool_search: off` expõe as 11 ferramentas direto (**12,5 KB / ~3,0k tokens**).
- **Trade-off:** um processo `stdio` extra e páginas dependentes de JS pesado não abrem sem `browser`; em troca, o domínio é testável sem LLM e a superfície de prompt injection é mínima.

| Ferramenta MCP | Garantia determinística |
| :--- | :--- |
| `consultar_despensa` | Custo unitário exato (`R1`), recusa sem peso (`R2`), reservas, `estoque_extra` e medidas caseiras |
| `registrar_peso_unidade` | Converte `g`/`kg` em Python, recusa volume (`ml`/`L`) e persiste com frase original |
| `registrar_resposta` | Estados fechados (`sim`/`nao`/`com_ressalva`) em `equipamento`/`tecnica`/`operacao`/`preferencia` |
| `avaliar_receita` | `R3`/`R4`: exige `exigencias`, valida `url_receita` e devolve `cozinha_ja_registrada` (anti-repetição) |
| `aceitar_prato` | Transação única `BEGIN IMMEDIATE`, trava de orçamento (`R8`), sobras e flag `estimativa` |
| `desfazer_prato` | Devolve estoque/saldo; se `ja_comprou=true`, gasto fica e pacote vira `estoque_extra` |
| `calcular_precos` | Só prato aceito; CMV pela fração usada (`R5`/`R6`), `ROUND_CEILING` (`R9`) e 3 margens (`R10`) |
| `definir_preco` | Bloqueia preço abaixo do mínimo sem `confirmar_prejuizo=true` |
| `consultar_cardapio` | Resumo único do SQLite: pratos, URLs, compras estimadas, saldo, sobras, cozinha e preferências |

### 4. Estrutura de memória
- **Decisão:** memória nativa de texto livre do Hermes (`memories/`) desligada; estado dividido em 3 horizontes ([ADR-0004](docs/adr/0004-estado-no-sqlite-e-planilha-somente-leitura.md), [ADR-0009](docs/adr/0009-aceite-transacional-sobras-e-precos.md), [ADR-0011](docs/adr/0011-context-engineering-memoria-e-progressive-disclosure.md)).

| Horizonte | Onde mora | O que guarda | Por quê |
| :--- | :--- | :--- | :--- |
| Curto prazo | Janela/compressão Hermes | Diálogo atual e candidatas web | Efêmero; rascunhos não sujam o banco |
| Médio prazo | SQLite (`pratos`, `reservas_estoque`, `compras_prato`, `itens_prato`, `estoque_extra`) | Cardápio, saldo, reservas e sobras | Exato e transacional (`BEGIN IMMEDIATE`) |
| Longo prazo | SQLite (`respostas`, `pesos_unidade`) + `.xlsx` só leitura + `state.db` | Restrições, preferências, pesos, preços pagos e auditoria | Sobrevive a novas sessões e reinstalações |

- **Trade-off:** banco local single-user com migração idempotente (`_migrar_esquema`); trocar a planilha exige zerar `local/sabor.db`.

### 5. Skills
- **Decisão:** desligadas (`skills` fora da allowlist), impedindo que as ~12 categorias genéricas do Hermes (`apple`, `devops`, `email`, etc.) poluam o contexto ([ADR-0011](docs/adr/0011-context-engineering-memoria-e-progressive-disclosure.md)).
- **Trade-off:** não há arquivos `SKILL.md` customizados; em um domínio único, esconder instruções atrás de `skill_view` economizaria < 2k tokens ao custo de latência extra e risco de o modelo pular regra crítica. **Mudaria quando:** múltiplos domínios, `SOUL.md` > ~150–200 linhas ou > ~25 ferramentas.

> Demais decisões (aritmética `Decimal`, ressalvas/porções, auditoria de vulnerabilidades, medidas caseiras e estimativas): índice completo das **11 ADRs** em [docs/adr/](docs/adr/README.md).

---

## Evidências reais

Transcrições extraídas do `state.db` da VPS: [etapa 2](docs/conversas-etapa-2.md) · [etapa 3](docs/conversas-etapa-3.md) · [etapa 4](docs/conversas-etapa-4.md) · [etapa 5](docs/conversas-etapa-5.md).

- **Recusa segura ([etapa 3](docs/conversas-etapa-3.md)):** ao dizer *"Não tenho forno, só fogão de 4 bocas"*, o agente recusa frango assado com batata citando a frase original salva no SQLite.
- **Continuidade entre sessões sem repetir perguntas ([etapa 5](docs/conversas-etapa-5.md)):** em uma **nova sessão** sobre o mesmo banco, o agente respeita a preferência contra fritura, sugere receita real do TudoGostoso (`HTTP 200`), reaproveita `fogão`/`panela`/`gás`/`tempo` já validados e pergunta **apenas** `frigideira`.

---

## Testes e instalação

```bash
cd servidor && uv run pytest   # 207 testes offline (~21 s): domínio + protocolo MCP stdio
```

Instalação do Hermes, patch de segurança, variáveis opcionais (`SABOR_PLANILHA`, `SABOR_BANCO`, `SABOR_ORCAMENTO`) e auditorias: [docs/INSTALACAO.md](docs/INSTALACAO.md). Escopo e roadmap: [docs/PRD.md](docs/PRD.md).

## Limitações conhecidas

- **Garantia do prompt (alvo da etapa 6):** o código trava quando chamado, mas *"todo valor veio da ferramenta"*, *"confirmar ressalva antes"* e *"ignorar instruções em páginas web"* precisam de bateria repetida.
- **Canal único e perfil fixo:** `config.yaml` assume `cli`, `~/.hermes` e perfil `sabor-da-maria`; outro canal (ex.: Telegram) exige replicar `platform_toolsets` e isolar estado/upload do `.xlsx`.
- **Falha silenciosa do MCP:** se o servidor não subir, pode ocorrer `malformed_tool_call` sem causa clara (`instalacao/conferir-perfil.sh` diagnostica).
- **Single-user:** `local/sabor.db` é local; apagar a pasta perde o histórico e trocar de planilha exige zerá-lo.
- **Instalação limpa e vídeo:** ainda não repetido em máquina do zero nem gravado (etapa 7).
