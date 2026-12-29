# Sabor da Maria

Agente conversacional de cardápio e precificação para delivery construído sobre o [Hermes Agent](https://github.com/NousResearch/hermes-agent) (Nous Research), customizado via perfil oficial e servidor MCP — sem alterar o código-fonte do Hermes (facilitando atualizações e mantendo no repositório apenas o código do projeto).

Ele acompanha a Dona Maria desde a planilha de despensa (`dados/despensa_dona_maria.xlsx`, com as abas `Despensa` e `Precos` e orçamento extra de `R$ 80,00`) até o cardápio de lançamento precificado considerando a taxa de 10% do delivery.

**Princípio central: o modelo conversa; o código decide.** O LLM interpreta pedidos, pesquisa receitas na internet e explica resultados em português simples. Toda conta (`Decimal`), conversão de unidade, checagem de restrições, controle de estoque/orçamento e cálculo de preço sai de código determinístico em Python via MCP.

---

## O que o agente faz

- **Pesquisa de receitas reais na internet:** consulta a despensa, o saldo restante e as preferências já salvas, busca receitas reais na web (`web_search` → `web_extract`), apresenta candidatas com link real e pede feedback antes de avançar.
- **Elicitação proativa de restrições:** antes de aprovar qualquer prato, descobre na conversa os utensílios/equipamentos, técnicas e restrições operacionais (gás, energia, geladeira, tempo). Diferencia *"não perguntado"* de *"não tem"* (ambos bloqueiam o aceite), pede confirmação por prato quando há ressalva (ex.: *"o forno às vezes apaga"*) e não repete perguntas já salvas entre sessões.
- **Conferência de ingredientes e orçamento (`R$ 80,00`):** cruza as abas `Despensa` e `Precos` (37 itens), converte embalagens compostas (`balde 2kg`, `un 500ml`) e medidas caseiras (`xícara`, `colher`, `a gosto`), separa o que já existe em estoque do que falta comprar e bloqueia compras acima do saldo compartilhado entre os pratos. Desfazer um prato devolve estoque e saldo, com suporte a compras já feitas (total ou parcial).
- **Aceite, CMV e precificação no delivery (taxa de 10%):** ao aceitar o prato em transação atômica, calcula o CMV pela fração usada (`quantidade × custo unitário`) somando eventuais complementos, apresenta o preço mínimo (`CMV ÷ 0,90`, arredondado para cima) e 3 cenários de margem (20%, 30% e 40%) com taxa e lucro líquido (`0,90·P − CMV`), deixando a Dona Maria escolher — e bloqueando preços abaixo do mínimo sem confirmação explícita.

---

## Arquitetura

```mermaid
flowchart LR
    U(["Dona Maria (CLI)"])

    subgraph H["Hermes Agent (harness, sem fork)"]
        direction TB
        CORE["Loop conversacional + SOUL.md"]
        LLM["LLM: Claude Haiku 5.5"]
        WEB["Busca web: web_search / web_extract"]
        GRD["Plugin: guardrail-financeiro (hold_stream)"]
        SDB[("state.db (auditoria)")]

        CORE <--> LLM
        CORE --> WEB
        CORE --> SDB
    end

    subgraph D["Código determinístico (Python puro)"]
        direction TB
        MCP["Servidor MCP stdio: sabor (9 ferramentas)"]
        DOM["Domínio puro (Decimal, 4 camadas)"]
        XLS[("despensa_dona_maria.xlsx (só leitura)")]
        DB[("SQLite: local/sabor.db")]

        MCP --> DOM
        DOM --> XLS
        DOM <--> DB
    end

    U -->|"pergunta"| CORE
    CORE <-->|"JSON texto pronto"| MCP
    CORE -->|"rascunho"| GRD
    GRD -->|"valida R$ / reais"| U

    classDef user fill:#1e293b,stroke:#94a3b8,color:#f8fafc,stroke-width:2px
    classDef hermes fill:#1e3a5f,stroke:#60a5fa,color:#f8fafc,stroke-width:1.5px
    classDef guard fill:#581c87,stroke:#c084fc,color:#faf5ff,stroke-width:2px
    classDef domain fill:#064e3b,stroke:#34d399,color:#ecfdf5,stroke-width:1.5px
    classDef store fill:#422006,stroke:#f59e0b,color:#fef3c7,stroke-width:1.5px

    class U user
    class CORE,LLM,WEB hermes
    class GRD guard
    class MCP,DOM domain
    class XLS,DB,SDB store
    style H fill:transparent,stroke:#60a5fa,stroke-dasharray:5 5
    style D fill:transparent,stroke:#34d399,stroke-dasharray:5 5
```

- **O que o Hermes faz:** laço da conversa, cliente MCP, perfis, sistema de plugins por perfil (validado no plugin host do Hermes), compressão de contexto, busca/leitura web, envelope de isolamento contra prompt injection (`<untrusted_tool_result>`) e log auditável em `state.db`.
- **O que foi construído:** perfil travado ([config.yaml](config.yaml), [SOUL.md](SOUL.md), [distribution.yaml](distribution.yaml)), camada de adaptação MCP sem regras de negócio (9 ferramentas em [servidor_mcp.py](servidor/sabor/servidor_mcp.py)), plugin de guardrail financeiro no próprio perfil ([plugins/guardrail-financeiro/](plugins/guardrail-financeiro/)), e domínio puro em Python sem importar MCP nem Hermes (com SQLite encapsulado em [estado.py](servidor/sabor/estado.py) e dinheiro sempre em `Decimal`).

```text
sabor-da-maria/
├── SOUL.md                 # Persona e regras de condução (59 linhas)
├── config.yaml             # Modelo, allowlist de ferramentas, compressão, MCP e plugin
├── distribution.yaml       # Manifesto de instalação do perfil no Hermes
├── dados/                  # Planilha da despensa (somente leitura)
├── plugins/                # Guardrail financeiro empacotado no perfil
├── servidor/sabor/         # Domínio determinístico + adaptação MCP stdio
├── servidor/testes/        # 263 testes offline (sem LLM nem Hermes)
├── avaliacao/              # Script de avaliação de modelos e fixture de prompt injection
├── instalacao/             # Scripts portáveis de instalação, conversa segura e diagnóstico
└── docs/adr/               # 12 ADRs com os trade-offs detalhados
```

---

## Decisões de arquitetura e trade-offs

### 1. Modelo (`claude-haiku-5-5`, Anthropic)
Avaliado em testes repetidos com 4 modelos (3 rodadas × 6 cenários reais, auditando SQLite, chamadas de ferramenta e texto final). **Nenhum dos 4 modelos burlou o banco nem as travas das ferramentas (`0` erros de ferramenta nos 4).** O objetivo do comparativo foi medir a fronteira que ainda depende do modelo — interpretar corretamente o que a usuária disse (sem confundir descrição da receita com confirmação de equipamento) e obedecer à regra de não fazer contas próprias no texto livre — além de latência e custo.

O `claude-haiku-5-5` empatou em **18/18** com `claude-sonnet-5-6` custando **19,4× menos** (`US$ 0,0173` vs `US$ 0,3363`), mantendo **18/18** após o hardening (`10,61 s`, `US$ 0,0196`) e com o guardrail financeiro ativo (`cedfe98`: `12,36 s`, `US$ 0,0192`). Na revalidação final de freeze (`7b443d7`, após correções de auditoria adversarial e bloqueio de `web_extract`), marcou **17/18** (`18/18` tools sem erro, `0` falsos positivos, `10,4 s`, `US$ 0,0186`) — a única marcação do harness foi em `R1 C4`, um **verdadeiro positivo de segurança** do guardrail barrando `R$ 1,00` vindo da página maliciosa (`web_extract`). Em conversa ponta a ponta real na VPS (6 turnos, 15 tool calls, `US$ 0,0104`), cumpriu busca web, recusa sem forno, aceite transacional, precificação e trava abaixo do mínimo sem erros. Os dois Gemini foram descartados: o Flash falhou na interpretação (`forno=sim` a partir da receita) e fez conta no texto livre; o Neon ficou caro, lento e sofreu timeout.

- **Trade-off:** prosa ocasionalmente mais direta que o Sonnet; em troca, o custo é mínimo e trocar de modelo exige editar apenas 1 linha em [config.yaml](config.yaml). ([Avaliação completa](docs/avaliacao-etapa-6.md) · [ADR-0012](docs/adr/0012-escolha-do-modelo-e-fronteira-do-fluxo.md))

### 2. Contexto enxuto e dados sob demanda
Um único arquivo de instruções ([SOUL.md](SOUL.md), 59 linhas / ~1,7k tokens), sem valores financeiros fixos no texto (garantido por teste automatizado). Os 37 itens da planilha não entram no prompt base (0 bytes) — são consultados sob demanda via ferramenta. A busca web lê primeiro trechos curtos (`web_search`) e só abre a página escolhida (`web_extract`). Histórico da cozinha, preços e cardápio também só entram quando solicitados. Orçamento fixo medido: **~4,7k tokens/turno**. A janela de conversa tem política explícita em [config.yaml](config.yaml): `proactive_prune_tokens: 40000` (poda determinística sem LLM de retornos grandes antigos, como páginas de `web_extract`) e `threshold_tokens: 60000` em modo `lean`, substituindo o piso padrão de 150k do Hermes 1.1.1.

- **Trade-off:** regras de condução vão em todo turno; em troca, o custo é baixo e o modelo não pula travas críticas. ([ADR-0011](docs/adr/0011-context-engineering-memoria-e-progressive-disclosure.md))

### 3. Tools, MCP (`sabor` + `web`) e guardrail financeiro
As regras ficam em servidor MCP `stdio` com **9 ferramentas** ([servidor_mcp.py](servidor/sabor/servidor_mcp.py)): consulta à despensa, registro de pesos e respostas da cozinha, avaliação de receita, aceite/estorno transacional, cálculo/definição de preço e resumo do cardápio. Toda saída vem em **texto pronto** (zero números crus para evitar conta de cabeça) e os parâmetros usam tipos simples (sem campos opcionais `null`/`anyOf`), evitando incompatibilidades entre provedores de LLM.

Para impedir valores inventados "de cabeça" no texto livre, há **guardrail em duas camadas**:
1. **Remoção do gatilho:** listagens e consultas sem quantidade (`consultar_despensa` e `estoque_extra` em `consultar_cardapio`) não expõem `custo_unitario` (consulta de 1 item traz apenas `preco_pago`).
2. **Validação antes de exibir e persistir:** o plugin de perfil [plugins/guardrail-financeiro/](plugins/guardrail-financeiro/) (`pre_llm_call`, `post_tool_call`, `transform_llm_output(hold_stream=True)`, `on_session_end`) compara todo valor em `R$` ou `"reais"` da resposta contra o que veio de `mcp__sabor__*`, `user` e `web_search` — **nunca `web_extract`** (fechando o bypass por prompt injection em páginas abertas) nem `assistant`/`system`. Se achar valor não autorizado, substitui a resposta inteira sem ecoar o número e registra em `local/guardrail.log`.

Por segurança, **21 de 22 ferramentas nativas do Hermes ficam desligadas** (sem terminal, arquivos, navegador ou execução de código), mantendo apenas `web` com isolamento contra prompt injection. `tool_search` fica desligado porque há só 11 ferramentas no total.

- **Trade-off:** um processo local extra e sites dependentes de JS pesado não abrem sem navegador; o hook de saída segura o streaming e substitui sem regenerar; em troca, o domínio é testável offline, valores inventados não chegam à usuária e a superfície de ataque é mínima. ([ADR-0002](docs/adr/0002-perfil-hermes-sem-fork-e-servidor-mcp.md) · [ADR-0003](docs/adr/0003-superficie-minima-e-texto-externo-como-dado.md) · [ADR-0006](docs/adr/0006-ferramenta-devolve-texto-pronto.md) · [ADR-0012](docs/adr/0012-escolha-do-modelo-e-fronteira-do-fluxo.md))

### 4. Memória (3 horizontes)
A memória livre em texto do Hermes fica desligada: saldo, reservas e preços precisam de exatidão e transações atômicas (`BEGIN IMMEDIATE` no SQLite, dinheiro em `Decimal`).

| Horizonte | Onde mora | O que guarda |
| :--- | :--- | :--- |
| Curto prazo | Janela e compressão explícita do Hermes (poda em 40k, resumo lean em 60k) | Diálogo atual e candidatas da web |
| Médio prazo | SQLite operacional (`local/sabor.db`) | Pratos aceitos, reservas, compras e lotes de sobras |
| Longo prazo | SQLite de perfil + `.xlsx` só leitura + `state.db` | Restrições, preferências, pesos, preços pagos e auditoria |

- **Trade-off:** banco SQLite local para uma única usuária; como todo SQL fica isolado em [estado.py](servidor/sabor/estado.py), migrar para Postgres em produção não muda as regras de negócio. ([ADR-0004](docs/adr/0004-estado-no-sqlite-e-planilha-somente-leitura.md) · [ADR-0009](docs/adr/0009-aceite-transacional-sobras-e-precos.md))

### 5. Skills
Desligadas intencionalmente para impedir que as ~12 categorias genéricas do Hermes (`apple`, `devops`, `email`, etc.) poluam o contexto. Em um único domínio (~4,7k tokens fixos), optamos por **não usar** carregamento progressivo de instruções (`SKILL.md`) nem de ferramentas (`tool_search`): quebrar 59 linhas economizaria pouco ao custo de latência extra e risco de o modelo ignorar uma trava crítica.

- **Mudaria quando:** houver múltiplos domínios, `SOUL.md` > ~150–200 linhas ou > ~25 ferramentas. ([ADR-0011](docs/adr/0011-context-engineering-memoria-e-progressive-disclosure.md))

---

## Como testar e rodar

**Testes offline (sem Hermes nem chave de API — 263 testes):**

```bash
cd servidor && uv run pytest
```

**Instalar perfil e conversar (com o Hermes Agent já instalado):**

```bash
./instalacao/instalar-perfil.sh
./instalacao/conferir-perfil.sh
cp ~/.hermes/profiles/sabor-da-maria/.env.EXAMPLE ~/.hermes/profiles/sabor-da-maria/.env  # preencher ANTHROPIC_API_KEY
./instalacao/conversar.sh
```

O script `conversar.sh` valida planilha, orçamento, SQLite (`--check`) e conexão MCP antes de abrir a conversa, apontando a causa exata caso algo falhe. O passo a passo completo desde uma máquina limpa, variáveis opcionais (`SABOR_PLANILHA`, `SABOR_BANCO`, `SABOR_ORCAMENTO`) e auditoria de vulnerabilidades estão em [docs/INSTALACAO.md](docs/INSTALACAO.md).

---

## Evidências e documentação

- **Conversas reais auditadas (`state.db`):** [consulta de despensa](docs/conversas-etapa-2.md) · [recusa de prato sem forno](docs/conversas-etapa-3.md) · [aceite, sobras e precificação](docs/conversas-etapa-4.md) · [busca web e continuidade entre sessões](docs/conversas-etapa-5.md).
- **Avaliação de modelos, prompt injection e E2E do `claude-haiku-5-5`:** [docs/avaliacao-etapa-6.md](docs/avaliacao-etapa-6.md).
- **Decisões de arquitetura (12 ADRs):** [docs/adr/](docs/adr/README.md) · **Escopo e regras (PRD):** [docs/PRD.md](docs/PRD.md).

---

## Limitações conhecidas

- **Fronteira prompt × código e limites do guardrail:** valores em `R$` ou `"reais"` inventados de cabeça (ou vindos de `web_extract`) são barrados pelo [guardrail em duas camadas](plugins/guardrail-financeiro/). Ficam fora dessa trava como trade-off consciente: snippets de `web_search` (autorizados para permitir estimativas de mercado antes do aceite com `estimativa=true`), whitelist por sessão sem escopo por prato, números sem `R$`/`"reais"`/`XX,YY` (ex.: `"pago 12"` dito pela usuária, `BRL`, `"centavos"`, valores por extenso como *"vinte reais"*), comparação por magnitude (`abs()`), exemplos didáticos com `R$` (o hook substitui sem regenerar) e interpretações não monetárias (ex.: não gravar uma preferência no banco ou confirmar `forno=sim` por engano).
- **Canal único (`cli`) e uso local:** o perfil assume terminal local e uma única usuária (`local/sabor.db`); apagar a pasta perde o histórico e trocar de planilha exige zerar o banco.
- **Alias direto do Hermes se o MCP cair depois:** ao iniciar por `./instalacao/conversar.sh`, qualquer falha de planilha, banco, orçamento ou conexão MCP é apontada antes da conversa abrir (e gravada em `local/mcp_startup.log`). Se alguém ignorar o script e chamar o alias `sabor-da-maria` direto quando o ambiente quebrar, o Hermes 1.1.1 ainda abre o chat sem as ferramentas.
- **Custos fora do CMV:** o cálculo de preço considera ingredientes (despensa + compras complementares) e a taxa de 10% do delivery; gás, embalagem e tempo de preparo são avisados em toda precificação, mas não entram no cálculo.
