# ADR-0008: Auditoria de vulnerabilidades antes de fechar cada etapa

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** Pedido do projeto ao fechar a etapa 1

## Contexto

Ao fechar a etapa 1, a auditoria encontrou duas vulnerabilidades em dependências Node de desenvolvimento do Hermes 1.1.1 (`parse5` 8.0.1 — alta; `minimatch` 10.2.6 — moderada), com correção disponível mas ainda não publicada pelo Hermes, e uma vulnerabilidade média em `pillow` 13.0.0 (`GHSA-rr9w-vmjp-9cg9`) sem versão corrigida.

## Decisão

1. **Portão por etapa:** antes de fechar cada etapa, rodar `hermes doctor`, `cd servidor && uv audit` e `uv audit --frozen` na pasta do Hermes. Vulnerabilidade com correção é resolvida antes de avançar.
2. **Patch mínimo de lockfile (exceção ao ADR-0002):** `instalacao/hermes-1.1.1-lockfile.patch` fixa `parse5` em `8.1.1` e `minimatch` em `11.0.10` via `overrides`, sem alterar código do Hermes.
3. **Risco aceito — `pillow` 13.0.0:** sem patch disponível e dependência direta do Hermes. O aviso exige `ImageMath` sobre um TIFF adulterado; o agente não recebe nem processa imagens. Reavaliar a cada etapa.

## O que custa

- A instalação ganha dois passos opcionais (aplicar o patch e refazer `--stage products`), amarrados ao Hermes 1.1.1.
- Um `hermes update` pode desfazer o patch — exige rodar `hermes doctor` de novo.
- Pacotes opcionais não instalados presentes no lockfile do Hermes (`pypdf`, `transformers`) continuam aparecendo no `uv audit --frozen`.

## Mudaria quando

O Hermes atualizar o lockfile (remove-se o patch), sair versão corrigida do `pillow`, ou o agente passar a processar imagens.

## Alternativas descartadas

- **Esperar sem prazo a correção do Hermes:** deixaria vulnerabilidade com fix conhecido aberta.
- **`hermes pm update --pnpm`:** atualizaria todas as dependências Node de uma vez.
