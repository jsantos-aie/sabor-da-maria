# Sabor da Maria

Agente que ajuda a Dona Maria a sair da despensa e chegar ao cardápio do delivery: o que dá para cozinhar com o que ela tem, o que falta comprar com os R$ 80,00 e quanto cobrar depois da taxa de 10%.

É um perfil do [Hermes Agent](https://github.com/NousResearch/hermes-agent) (Nous Research) com um servidor MCP próprio. Não é um fork.

**O modelo conversa. O código decide.**

- Requisitos e etapas: [docs/PRD.md](docs/PRD.md)
- Decisões de arquitetura: [docs/adr/](docs/adr/README.md)

## Onde o projeto está

| Etapa | Situação |
| :--- | :--- |
| 1. Instalação | Concluída em 2026-12-26 |
| 2. Estrutura mínima | Não iniciada |
| 3. Perguntas e viabilidade | Não iniciada |
| 4. Aceite, CMV e preço | Não iniciada |
| 5. Busca de receitas | Não iniciada |
| 6. Conversas de teste | Não iniciada |
| 7. Entrega | Não iniciada |

Ainda não há código. Esta versão do repositório deixa o ambiente pronto.

## O que há aqui

```
.
├── dados/
│   └── despensa_dona_maria.xlsx   # o que ela comprou e quanto pagou. Só leitura
├── docs/
│   ├── PRD.md
│   └── adr/                       # uma decisão por arquivo
└── servidor/                      # servidor MCP (Python, uv)
    ├── pyproject.toml
    ├── uv.lock
    └── testes/
```

`distribution.yaml`, `SOUL.md` e `config.yaml` entram na etapa 2.

## Instalação (etapa 1)

Testado em Ubuntu 26.04. Precisa de `git` e `curl`.

### 1. uv

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. Dependências do servidor

```bash
cd servidor && uv sync
```

Instala `mcp`, `openpyxl` e, para desenvolvimento, `pytest`. O Python 3.14 é baixado pelo `uv` se a máquina não tiver.

### 3. Hermes Agent

Sem o navegador e sem o controle do computador, porque o agente não usa nenhum dos dois ([ADR-0008](docs/adr/0008-superficie-minima-de-ferramentas.md)).

```bash
curl -fsSL https://raw.githubusercontent.com/NousResearch/hermes-agent/main/scripts/install.sh | bash -s -- --skip-browser --skip-computer-use --no-gateway-service
```

O Hermes fica em `~/.hermes`, fora deste repositório.

### 4. Modelo

```bash
hermes setup
```

Escolha o provedor e informe a chave. A chave fica em `~/.hermes/.env` e nunca entra no repositório.

## Conferir

```bash
cd servidor && uv run pytest --version
```

```bash
hermes doctor
```

```bash
hermes chat -q "oi" --oneshot
```

No `hermes doctor`, os avisos de Chromium e `computer_use` ausentes são esperados. Ele também lista chaves opcionais não configuradas (Discord, busca no X, geração de imagem) e uma vulnerabilidade npm em pacotes internos do Hermes. Nenhum desses impede o uso.

O modelo é provisório. A escolha definitiva sai das conversas de teste da etapa 6.

## Versões usadas

| O quê | Versão |
| :--- | :--- |
| Hermes Agent | 1.1.1 (2026.9.24), canal stable |
| uv | 0.14.0 |
| Python (servidor) | 3.14 |
| Modelo (provisório) | `gemini-4-neon`, pela API do Gemini |
| mcp | 2.4.1 |
| openpyxl | 3.1.5 |
| pytest | 9.2.0 |
