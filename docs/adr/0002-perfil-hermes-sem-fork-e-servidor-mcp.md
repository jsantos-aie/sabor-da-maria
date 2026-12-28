# ADR-0002: Perfil do Hermes sem fork e regras em servidor MCP

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD §6 e etapa 2

## Contexto

O projeto usa o Hermes Agent (Nous Research) sem forká-lo. As regras de negócio precisam rodar em código determinístico, isolado do Hermes e testável sem modelo. Ao testar a instalação do perfil na prática, quatro comportamentos do Hermes divergiram da documentação:

1. Sem `distribution_owned` no `distribution.yaml`, o instalador copia a pasta inteira (incluindo `.git`, testes e docs), não apenas `SOUL.md`/`config.yaml`.
2. O instalador recusa qualquer pasta que contenha links simbólicos (como `servidor/.venv`), mesmo fora de `distribution_owned`.
3. `${HERMES_HOME}` aponta para a pasta do perfil no `mcp test`, mas para `~/.hermes` durante a conversa (processo compartilhado entre perfis).
4. O `hermes chat` sobe um processo de gateway em segundo plano que guarda estado e versão do servidor MCP; além disso, sob `set -o pipefail`, `hermes gateway status | grep -q "Running manually"` falhava por `SIGPIPE` e não parava o gateway antigo.

## Decisão

- **Sem fork:** o Hermes fica instalado fora do repositório; aqui vivem apenas o perfil (`distribution.yaml`, `SOUL.md`, `config.yaml`), o plugin de guardrail (`plugins/guardrail-financeiro/`, validado no plugin host do Hermes) e o servidor MCP em `servidor/`.
- **Duas camadas no servidor:** domínio puro (`unidades.py`, `medidas.py`, `formatacao.py`, `despensa.py`, `dinheiro.py`, `estado.py`, `consulta.py`, `viabilidade.py`, `precos.py`, `cardapio.py`, sem importar MCP nem Hermes) e borda fina (`servidor_mcp.py`, sem contas). Toda escrita SQLite fica encapsulada em `estado.py`, e `analisar_receita` recebe `(despensa, estado, con)` por injeção dentro da transação de `aceitar_prato`.
- **Empacotamento dentro do perfil:** `distribution_owned` lista apenas o necessário (incluindo `plugins`, de forma que `guardrail-financeiro` é instalado dentro do próprio perfil sem poluir `~/.hermes/plugins/`); `config.yaml` usa `${userHome}/.hermes/profiles/sabor-da-maria/servidor` e habilita `plugins.enabled: [guardrail-financeiro]`; `instalacao/instalar-perfil.sh` é portável (macOS e Linux, via `cp -R` + `find` removendo caches e symlinks, sem depender de Git), captura a saída de `hermes gateway status` antes do `grep` (negando `not running|inactive|stopped` para evitar falso aviso) e roda o preflight (`python -m sabor.servidor_mcp --check`) ao final.
- **Diagnóstico de falha no startup do MCP:** `verificar_ambiente()` (`--check`) valida planilha, `SABOR_ORCAMENTO` e acesso ao SQLite antes da conversa; falhas de execução são gravadas em `stderr` e em `local/mcp_startup.log`. O script `instalacao/conversar.sh` executa o preflight e `sabor-da-maria mcp test sabor` em modo *fail-fast* antes de abrir o chat; `instalacao/conferir-perfil.sh` também roda esse preflight primeiro e confirma o plugin `guardrail-financeiro` habilitado.

## O que custa

- O caminho supõe o Hermes em `~/.hermes` e o perfil chamado `sabor-da-maria`.
- O perfil instalado é uma cópia: mudou o código, o plugin ou o prompt, é preciso rodar `./instalacao/instalar-perfil.sh` de novo.
- Quem ignorar `./instalacao/conversar.sh` e chamar o alias `sabor-da-maria` direto quando o ambiente quebrar depois ainda esbarra no comportamento interno do Hermes 1.1.1 (abre o chat sem ferramentas e falha na API sem apontar a causa); `./instalacao/conferir-perfil.sh` e `local/mcp_startup.log` mostram o motivo.

## Mudaria quando

Precisar alterar o laço interno do Hermes, ou instalar perfis com nomes/pastas arbitrárias (virando pacote CLI em vez de caminho fixo no `config.yaml`).

## Alternativas descartadas

- **Fork do Hermes ou agente do zero:** custo desnecessário de manutenção em 7 dias de projeto.
- **`${HERMES_HOME}` no caminho do MCP:** passa no `mcp test` e quebra na conversa real.
- **Regras dentro de `servidor_mcp.py`:** acoplaria os testes unitários ao protocolo MCP.
