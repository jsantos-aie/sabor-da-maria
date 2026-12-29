# ADR-0008: Auditoria de vulnerabilidades antes de fechar cada etapa

- **Status:** Aceita (revisada no freeze `2121b01`)
- **Data:** 2026-12-26 (atualizada em 2026-12-28)
- **Origem:** Pedido do projeto ao fechar a etapa 1

## Contexto

Ao fechar a etapa 1, a auditoria encontrou duas vulnerabilidades em dependências Node de desenvolvimento do Hermes 1.1.1 (`parse5` 8.0.1 — alta; `minimatch` 10.2.6 — moderada) e uma vulnerabilidade média em `pillow` 13.0.0 (`GHSA-rr9w-vmjp-9cg9`) sem versão corrigida. Inicialmente mantivemos um patch local de lockfile (`hermes-1.1.1-lockfile.patch`), mas na revisão final de simplicidade concluímos que manter 146 linhas de patch para dependências dev/lint do Hermes contradizia o espírito *"sem fork"* do [ADR-0002](0002-perfil-hermes-sem-fork-e-servidor-mcp.md) e quebrava em atualizações futuras.

## Decisão

1. **Portão por etapa:** antes de fechar cada etapa, rodar `hermes doctor`, `cd servidor && uv audit` e `uv audit --frozen` na pasta do Hermes. Vulnerabilidade com correção nas dependências do **nosso servidor** é resolvida antes de avançar.
2. **Zero patches no Hermes:** o arquivo `instalacao/hermes-1.1.1-lockfile.patch` foi removido no freeze `2121b01`. `parse5` e `minimatch` são dependências Node de testes/lint do próprio Hermes e não são executadas no runtime da conversa (risco aceito até o Hermes publicar lockfile atualizado).
3. **Risco aceito — `pillow` 13.0.0:** sem patch disponível e dependência direta do Hermes. O aviso exige `ImageMath` sobre um TIFF adulterado; o agente não recebe nem processa imagens. Reavaliar a cada atualização.

## O que custa

- O `uv audit` / auditoria Node no Hermes 1.1.1 continua listando `parse5`, `minimatch` (dev/lint) e `pillow`, além dos pacotes opcionais não instalados (`pypdf`, `transformers`).

## Mudaria quando

O Hermes atualizar as dependências em release estável, sair versão corrigida do `pillow`, ou o agente passar a processar imagens ou executar tooling Node em produção.

## Alternativas descartadas

- **Manter patch de lockfile no repositório (descartada no freeze):** adicionava 146 linhas frágeis a updates do Hermes para cobrir deps Node de dev/lint que não rodam no agente.
- **`hermes pm update --pnpm`:** atualizaria todas as dependências Node de uma vez.
