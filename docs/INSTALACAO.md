# Instalação, uso e auditoria

Testado em Ubuntu 26.04. Precisa de `git` e `curl`.

> Para apenas **revisar as contas e os testes**, não é preciso instalar o Hermes nem configurar chave de API: basta rodar `cd servidor && uv run pytest`.

## 1. `uv`

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

## 2. Dependências do servidor

```bash
cd servidor && uv sync
```

Instala `mcp`, `openpyxl` e, para desenvolvimento, `pytest`. O Python 3.14 é baixado pelo `uv` se a máquina não tiver.

## 3. Hermes Agent

Sem navegador e sem controle do computador ([ADR-0003](adr/0003-superficie-minima-e-texto-externo-como-dado.md)). O Hermes fica em `~/.hermes`, fora deste repositório.

```bash
curl -fsSL https://raw.githubusercontent.com/NousResearch/hermes-agent/main/scripts/install.sh | bash -s -- --skip-browser --skip-computer-use --no-gateway-service
```

## 4. Correção de segurança no Hermes (opcional)

O Hermes 1.1.1 traz duas dependências Node vulneráveis (`parse5` e `minimatch`), usadas apenas nos testes e no lint dele ([ADR-0008](adr/0008-auditoria-de-vulnerabilidades.md)). Não afeta o comportamento da conversa. Na raiz deste repositório:

```bash
git -C ~/.hermes/hermes-agent apply "$(pwd)/instalacao/hermes-1.1.1-lockfile.patch"
curl -fsSL https://raw.githubusercontent.com/NousResearch/hermes-agent/main/scripts/install.sh | bash -s -- --stage products --non-interactive --skip-browser --skip-computer-use --no-gateway-service
```

Se o `git apply` falhar, a versão do Hermes mudou: não force — rode `hermes doctor` para conferir se a correção já veio de fábrica.

## 5. Instalar e conferir o perfil

Na raiz deste repositório:

```bash
./instalacao/instalar-perfil.sh
./instalacao/conferir-perfil.sh
```

O script cria uma cópia limpa (o Hermes recusa pastas com links simbólicos), instala o perfil `sabor-da-maria` em `~/.hermes/profiles/` (empacotando também o plugin `plugins/guardrail-financeiro/` via `distribution_owned`), para o gateway manual antigo se estiver rodando ([ADR-0002](adr/0002-perfil-hermes-sem-fork-e-servidor-mcp.md)) e prepara o ambiente do servidor.

O `instalar-perfil.sh` já roda o preflight (`python -m sabor.servidor_mcp --check`) ao final da instalação para falhar cedo se a planilha, o orçamento ou o SQLite estiverem inválidos.

O `conferir-perfil.sh` executa o mesmo preflight, valida que o servidor MCP `sabor` responde com as 9 ferramentas, confirma que entre as ferramentas nativas do Hermes **apenas `web`** (`web_search` / `web_extract`) está ligada ([ADR-0010](adr/0010-busca-web-medidas-caseiras-e-estimativas.md)) e verifica se o plugin `guardrail-financeiro` está instalado e habilitado no perfil ([ADR-0012](adr/0012-escolha-do-modelo-e-fronteira-do-fluxo.md)). Saída esperada no final:

```text
== Ferramentas do Hermes ligadas na conversa
Apenas 'web' (busca e leitura de páginas) + servidor MCP 'sabor'.

== Plugin de guardrail financeiro
OK: plugin 'guardrail-financeiro' habilitado.
```

> Reinstale rodando `./instalacao/instalar-perfil.sh` sempre que mudar o código, o plugin, o `SOUL.md` ou o `config.yaml`. A pasta `local/` (SQLite) é preservada.

## 6. Chave do modelo

```bash
cp ~/.hermes/profiles/sabor-da-maria/.env.EXAMPLE ~/.hermes/profiles/sabor-da-maria/.env
```

Preencha `ANTHROPIC_API_KEY` (nunca entra no Git). O modelo padrão é `claude-haiku-5-5`, escolhido no benchmark da etapa 6 ([avaliacao-etapa-6.md](avaliacao-etapa-6.md), [ADR-0012](adr/0012-escolha-do-modelo-e-fronteira-do-fluxo.md)).

## 7. Conversar e inspecionar

```bash
# Entrada recomendada (valida planilha, orçamento, SQLite e conexão MCP antes de abrir o chat)
./instalacao/conversar.sh

# Pergunta única com checagem prévia
./instalacao/conversar.sh chat -q "Quanto me custam 200 g de frango?" --oneshot

# Preflight isolado do servidor MCP (sem abrir o Hermes)
uv run --directory ~/.hermes/profiles/sabor-da-maria/servidor --no-dev python -m sabor.servidor_mcp --check

# Alias direto do Hermes (pula a checagem prévia)
sabor-da-maria
sabor-da-maria chat --resume latest
```

Se o servidor MCP falhar no startup ou no preflight, a causa é gravada no `stderr` e em `~/.hermes/profiles/sabor-da-maria/local/mcp_startup.log`. Bloqueios do plugin `guardrail-financeiro` (valores monetários não vindos das ferramentas nem da usuária) são gravados em `~/.hermes/profiles/sabor-da-maria/local/guardrail.log`.

Os registros das conversas e chamadas de ferramenta ficam em `~/.hermes/profiles/sabor-da-maria/state.db` (tabela `messages`). O estado da Dona Maria (`respostas` e `pesos_unidade`) fica em `~/.hermes/profiles/sabor-da-maria/local/sabor.db`. Para zerar entre testes:

```bash
rm -f ~/.hermes/profiles/sabor-da-maria/local/sabor.db*
```

### Variáveis de ambiente opcionais do servidor MCP

| Variável | Padrão | Uso |
| :--- | :--- | :--- |
| `SABOR_PLANILHA` | `dados/despensa_dona_maria.xlsx` | Aponta para outro `.xlsx` com abas `Despensa` e `Precos` |
| `SABOR_BANCO` | `local/sabor.db` | Aponta para outro arquivo SQLite |
| `SABOR_ORCAMENTO` | `80.00` | Sobrescreve o orçamento inicial para compras extras |

> Ao trocar a planilha por outra diferente, zere `local/sabor.db` para não misturar reservas e pesos salvos da despensa anterior.

### Reproduzir o benchmark da etapa 6

O script faz backup e restauração automática de `local/sabor.db` ao final (incluindo em caso de erro):

```bash
uv run --project servidor python avaliacao/rodar_etapa6.py --provedor anthropic --modelo claude-haiku-5-5 \
  --rodadas 3 --servir-fixture-ip <IP_PUBLICO> --saida /tmp/etapa6_haiku.json
```

Resultados consolidados em [avaliacao-etapa-6.md](avaliacao-etapa-6.md).

## 8. Auditoria de segurança

Executada antes de fechar cada etapa ([ADR-0008](adr/0008-auditoria-de-vulnerabilidades.md)):

```bash
hermes doctor
cd servidor && uv audit
cd ~/.hermes/hermes-agent && UV_NO_CONFIG=1 uv audit --frozen
```

No `hermes doctor`, avisos de Chromium, `computer_use` e chaves opcionais (Discord, X, geração de imagem) são esperados.

Situação em 2026-12-28 (fechamento da etapa 7 — instalação limpa validada em clone zerado):

| Onde | Resultado |
| :--- | :--- |
| Servidor do projeto | Nenhuma vulnerabilidade conhecida (38 pacotes) |
| Hermes, pacotes Node instalados | Nenhuma, depois do patch |
| Hermes, pacotes Python instalados | `pillow` 13.0.0 (`GHSA-rr9w-vmjp-9cg9`, média, sem correção — risco aceito no ADR-0008) |

O `uv audit --frozen` do Hermes também aponta `pypdf` e `transformers`, que são opcionais e não estão instalados.

## 9. Versões usadas

| O quê | Versão |
| :--- | :--- |
| Hermes Agent | 1.1.1 (2026.9.24), canal stable |
| `uv` | 0.14.0 |
| Python (servidor) | 3.14 |
| Perfil `sabor-da-maria` | `1.0.0` |
| Modelo (padrão) | `claude-haiku-5-5` (API da Anthropic) |
| `mcp` | 2.4.1 |
| `openpyxl` | 3.1.5 |
| `pytest` | 9.2.0 |
