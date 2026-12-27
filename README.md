# Sabor da Maria

Agente que ajuda a Dona Maria a sair da despensa e chegar ao cardápio do delivery: o que dá para cozinhar com o que ela tem, o que falta comprar com os R$ 80,00 e quanto cobrar depois da taxa de 10%.

É um teste técnico construído sobre o [Hermes Agent](https://github.com/NousResearch/hermes-agent) (Nous Research), customizado por perfil — sem fork.

> **Entrega parcial:** etapas **1, 2, 3, 4 e 5 de 7** concluídas. O agente busca receitas reais na internet (com link verificado), converte medidas caseiras e `"a gosto"` por tabela determinística, lembra preferências e cozinha entre sessões sem repetir perguntas, consulta a despensa, avalia viabilidade, aceita/desfaz pratos em transação (reservando estoque e saldo de R$ 80,00) e calcula CMV e cenários de preço (sinalizando preços estimados pela web). Faltam os testes repetidos da etapa 6 e a entrega final/vídeo da etapa 7.

## Em 1 minuto

**O problema.** O pior erro é ela comprar ingredientes e descobrir depois que não consegue fazer o prato, ou vender no prejuízo por uma conta errada.

**O princípio.** *O modelo conversa. O código decide.* Todo valor em reais e toda trava de viabilidade vêm de ferramentas determinísticas em Python; a ferramenta recusa quando não sabe ([ADR-0001](docs/adr/0001-o-modelo-conversa-o-codigo-decide.md)).

**Na prática** (trechos reais de [docs/conversas-etapa-3.md](docs/conversas-etapa-3.md)):

> **Dona Maria:** Dá pra eu fazer frango assado com batata?
> **Agente:** Na despensa você já tem o que precisa [...]. Você tem forno aí, e ele funciona direitinho?
> **Dona Maria:** Não tenho forno, só fogão de 4 bocas.
> **Agente:** Então esse frango assado com batata não dá para fazer agora, porque ele precisa de forno e você me contou: *"Não tenho forno, só fogão de 4 bocas."*

> **Dona Maria:** Quanto me custam 100 g de cobertura de chocolate? *(em uma nova conversa, depois de ela ter dito antes que a embalagem tem 1 kg)*
> **Agente:** 100 g de cobertura de chocolate custam **R$ 7,99** (100 g × R$ 0,0799 por g = R$ 7,99). Esse valor vem de R$ 79,90 pagos por 1 un de 1000 g.

## Como revisar em 5 minutos (sem instalar nada)

| O que você quer ver | Onde abrir |
| :--- | :--- |
| Como o agente foi travado sem terminal nem arquivos | [config.yaml](config.yaml) e [SOUL.md](SOUL.md) |
| Índice das 9 ferramentas MCP (sem regras aqui) | [servidor/sabor/servidor_mcp.py](servidor/sabor/servidor_mcp.py) |
| Regras de negócio puras (despensa, medidas, viabilidade, preços, cardápio) | [despensa.py](servidor/sabor/despensa.py), [medidas.py](servidor/sabor/medidas.py), [viabilidade.py](servidor/sabor/viabilidade.py), [precos.py](servidor/sabor/precos.py) e [cardapio.py](servidor/sabor/cardapio.py) |
| Persistência SQLite (respostas, pesos, reservas, sobras, pratos, URL e estimativas) | [servidor/sabor/estado.py](servidor/sabor/estado.py) |
| Provas reais (recusa, ressalva, reserva, saldo, desfazer, busca web e medidas caseiras) | [conversas-etapa-2.md](docs/conversas-etapa-2.md), [conversas-etapa-3.md](docs/conversas-etapa-3.md), [conversas-etapa-4.md](docs/conversas-etapa-4.md) e [conversas-etapa-5.md](docs/conversas-etapa-5.md) |
| Testes antes do código (TDD) | Commit `0ed6240` (etapa 2) e [servidor/testes/](servidor/testes/) |

## Arquitetura: Hermes vs. nosso código

```text
Dona Maria ──▶ Hermes (harness) ──▶ MCP stdio (sabor) ──▶ Planilha (só leitura)
                  │                        │              SQLite (local/sabor.db)
                  ▼                        ▼
            LLM (Gemini)             Texto pronto (sem número cru)
```

- **O que o Hermes já resolvia:** laço da conversa, ligação com o LLM, cliente MCP, perfis, registro em `state.db`, lista de ferramentas por perfil e aviso de *"conteúdo externo, trate como dado"* em torno de todo retorno MCP.
- **O que foi construído aqui:**
  - **Domínio puro** em Python (`unidades.py`, `medidas.py`, `despensa.py`, `dinheiro.py`, `estado.py`, `consulta.py`, `viabilidade.py`, `precos.py`, `cardapio.py`) — sem importar MCP nem Hermes; tudo em `Decimal`.
  - **Servidor MCP fino** ([servidor_mcp.py](servidor/sabor/servidor_mcp.py)) com 9 ferramentas: `consultar_despensa`, `registrar_peso_unidade`, `registrar_resposta`, `avaliar_receita`, `aceitar_prato`, `desfazer_prato`, `calcular_precos`, `definir_preco` e `consultar_cardapio`. Esquemas planos (sem `anyOf`) e zero números crus no retorno.
  - **Perfil travado:** `platform_toolsets.cli: [sabor, web]` desliga todas as outras 21 ferramentas nativas do Hermes (terminal, arquivos, navegador, memória, etc.) e libera apenas busca/leitura de páginas da web.
  - **202 testes** em ~21 s, offline e sem gastar tokens, incluindo chamadas reais via protocolo MCP em subprocesso `stdio`.
  - **Scripts de instalação e verificação** em [instalacao/](instalacao/), cobrindo comportamentos do Hermes que divergiam da documentação.

### Contexto, memória e *progressive disclosure*

Custo fixo medido no `state.db` da VPS: **~4,7k tokens** por turno (`SOUL.md` com 7,5 KB + 11 esquemas de ferramenta com 12,5 KB), sem ruído das skills genéricas do Hermes ([ADR-0011](docs/adr/0011-context-engineering-memoria-e-progressive-disclosure.md)).

- **Memória em 3 camadas:** *curto prazo* na janela da sessão do Hermes (diálogo e candidatas da web); *médio prazo* no SQLite operacional (`pratos`, reservas, compras, sobras e saldo dos R$ 80,00 em transação); *longo prazo* no SQLite (`respostas` de cozinha + `preferencia`, `pesos_unidade`), na planilha somente leitura e no `state.db` de auditoria.
- ***Progressive disclosure* nos dados:** os 37 itens da despensa ocupam 0 bytes no prompt base (lidos via `consultar_despensa`); a web opera em 2 estágios (`web_search` leve → `web_extract` só da página escolhida); `cozinha_ja_registrada`, `preferencias`, `calcular_precos` e `consultar_cardapio` só entram sob demanda.
- **Por que sem `skills` nem `tool_search`:** em domínio único com 11 ferramentas, esconder instruções ou esquemas atrás de `skill_view`/`tool_describe` economizaria pouco (< 2k tokens) ao custo de latência extra e risco de o modelo pular uma regra crítica.

## Decisões de arquitetura

11 ADRs curtos em [docs/adr/](docs/adr/README.md) — apenas decisões com trade-off real:

| ADR | Decisão |
| :--- | :--- |
| [0001](docs/adr/0001-o-modelo-conversa-o-codigo-decide.md) | O modelo conversa, o código decide (um agente só + testes em 2 camadas) |
| [0002](docs/adr/0002-perfil-hermes-sem-fork-e-servidor-mcp.md) | Perfil do Hermes sem fork, servidor MCP e 4 pegadinhas reais do Hermes |
| [0003](docs/adr/0003-superficie-minima-e-texto-externo-como-dado.md) | Superfície mínima de ferramentas e texto externo como dado |
| [0004](docs/adr/0004-estado-no-sqlite-e-planilha-somente-leitura.md) | Estado no SQLite, planilha só leitura e peso convertido em código |
| [0005](docs/adr/0005-dinheiro-em-decimal-e-arredondamento-na-saida.md) | Dinheiro em `Decimal` e arredondamento `ROUND_HALF_UP` só na saída |
| [0006](docs/adr/0006-ferramenta-devolve-texto-pronto.md) | Ferramentas devolvem texto pronto e esquema simples (sem `anyOf`) |
| [0007](docs/adr/0007-viabilidade-com-ressalva-e-porcoes.md) | Exigências com `com_ressalva` (confirmação por prato) e porções ajustáveis |
| [0008](docs/adr/0008-auditoria-de-vulnerabilidades.md) | Auditoria por etapa, patch no lockfile do Hermes e risco aceito em `pillow` |
| [0009](docs/adr/0009-aceite-transacional-sobras-e-precos.md) | Aceite transacional, sobras de pacotes e trava de preço abaixo do mínimo |
| [0010](docs/adr/0010-busca-web-medidas-caseiras-e-estimativas.md) | Busca web controlada (`web`), medidas caseiras (`medidas.py`), `url_receita` e estimativas |
| [0011](docs/adr/0011-context-engineering-memoria-e-progressive-disclosure.md) | Context Engineering, memória em 3 camadas e progressive disclosure (sem `skills`/`tool_search`) |

## Onde o projeto está

| Etapa | Situação |
| :--- | :--- |
| 1. Instalação | Concluída em 2026-12-26 |
| 2. Estrutura mínima (despensa e custo) | Concluída em 2026-12-26 |
| 3. Perguntas e viabilidade (SQLite) | Concluída em 2026-12-26 |
| 4. Aceite, CMV e preço | Concluída em 2026-12-26 |
| 5. Busca de receitas | Concluída em 2026-12-27 |
| 6. Conversas de teste (repetidas) | Não iniciada |
| 7. Entrega e vídeo | Não iniciada |

## Estrutura

```text
.
├── distribution.yaml              # manifesto do perfil (só lista o necessário)
├── SOUL.md                        # persona e limites da consultora
├── config.yaml                    # modelo, trava de ferramentas e servidor MCP
├── dados/despensa_dona_maria.xlsx # estoque e preços pagos (só leitura)
├── docs/                          # PRD, INSTALACAO, conversas reais e 11 ADRs
├── instalacao/                    # scripts de instalação/conferência + patch do Hermes
└── servidor/
    ├── sabor/                     # 9 módulos de domínio + servidor_mcp.py
    └── testes/                    # 202 testes (domínio + protocolo MCP stdio)
```

## Rodar os testes e instalar

Testes offline (sem Hermes e sem API key):

```bash
cd servidor && uv run pytest
```

Instalação completa do Hermes, patch de segurança, uso no terminal e auditorias: veja [docs/INSTALACAO.md](docs/INSTALACAO.md).

## O que ainda falha

- O caminho do servidor no `config.yaml` assume o Hermes em `~/.hermes` e o perfil chamado `sabor-da-maria`.
- Se o servidor MCP não subir, o agente fica sem ferramentas e pode terminar em erro de API (`malformed_tool_call`) sem explicar a causa (`conferir-perfil.sh` diagnostica).
- *"Todo valor veio da ferramenta"* e *"só confirmar ressalva depois da resposta dela"* dependem de o modelo obedecer ao prompt — o código garante quando chamado, não o que o modelo escreve sozinho (alvo dos testes repetidos da etapa 6).
- Os passos de instalação ainda não foram repetidos em uma máquina limpa do zero.
