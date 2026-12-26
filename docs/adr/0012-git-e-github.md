# ADR-0012: Git e GitHub, um repositório só

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** pedido do projeto ("usar o GitHub para salvar e versionar tudo") e PRD ("Entrega: repositório e vídeo")

## Contexto

A entrega é um repositório. O Hermes instala um perfil a partir de uma pasta local ou de uma URL Git, e a documentação dele mostra o `distribution.yaml` na raiz do repositório. A documentação do Hermes lista o que nunca deve ir para o repositório de um perfil: credenciais, memórias, sessões, bancos de estado e a pasta `local/`.

## Decisão

- Um repositório só, no GitHub, cuja raiz é o perfil do Hermes. Nele ficam o perfil, o servidor MCP (`servidor/`), a planilha (`dados/`), o PRD e os ADRs (`docs/`).
- O repositório começa **privado**. Abrir é uma decisão da entrega.
- Ficam fora do Git: `.env` e qualquer credencial, `local/` (o banco SQLite), ambientes virtuais, caches e os dados de uso do Hermes. O `.gitignore` segue a lista recomendada pela documentação de distribuições do Hermes.
- Entram no Git: `uv.lock` e a planilha.
- Commits pequenos, em português, um por passo que funciona. O histórico acompanha as etapas do PRD.

## O que custa

- Perfil e servidor versionam juntos. Não dá para publicar um sem o outro.
- A raiz do repositório precisa seguir o formato que o Hermes espera, o que limita como organizar as pastas.
- O estado local (banco, memórias) não tem cópia. Perdeu a máquina, perdeu a conversa.
- Por padrão, o instalador do Hermes copia só `SOUL.md`, `config.yaml`, `mcp.json`, `skills/`, `cron/jobs.json` e `distribution.yaml`. `servidor/` e `dados/` não vão junto, a menos que entrem na lista `distribution_owned` do manifesto. Estar no mesmo repositório não basta para o perfil instalado achar o servidor: isso se resolve na etapa 2.

> **Correção (2026-12-26):** o item acima sobre o que o instalador copia veio da documentação do Hermes. Na prática, sem `distribution_owned` ele copia a pasta inteira. O que vale está no [ADR-0015](0015-servidor-dentro-do-perfil.md).

## Mudaria quando

- O servidor passar a ser usado por outro agente. Aí ele ganha repositório próprio.
- A entrega pedir repositório público. Antes de abrir, rever a planilha e o histórico em busca de dados pessoais.

## Alternativas descartadas

- **Dois repositórios (perfil e servidor):** duas versões para manter alinhadas em um projeto de 7 dias.
- **Perfil em uma subpasta:** a documentação do Hermes só descreve o manifesto na raiz. Não foi testado.
