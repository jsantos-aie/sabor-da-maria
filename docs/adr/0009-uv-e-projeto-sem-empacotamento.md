# ADR-0009: `uv` e projeto sem empacotamento em `servidor/`

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** configuração inicial (Etapa 1). O PRD pede `uv run pytest`; o restante foi decidido ao montar o ambiente

## Contexto

O servidor tem três dependências: `mcp`, `openpyxl` e, só em desenvolvimento, `pytest`. A entrega exige instalação testada em uma pasta limpa, só com os passos do README (Etapa 7). O Hermes vai iniciar o servidor por um comando declarado no `config.yaml`.

## Decisão

- O ambiente Python de `servidor/` é gerenciado pelo `uv`. O `pyproject.toml` declara as dependências e o `uv.lock` vai para o Git.
- `pytest` fica no grupo `dev`, fora das dependências de execução.
- O projeto é uma aplicação sem empacotamento (`[tool.uv] package = false`): o código roda a partir da pasta, sem etapa de build. Os testes acham o pacote `sabor` por `pythonpath = ["."]` na configuração do pytest.
- Python fixado em 3.14 no arquivo `.python-version`, com `requires-python = ">=3.12"`.
- O ambiente do Hermes e o do servidor são separados. O Hermes mantém o próprio Python em `~/.hermes`.

## O que custa

- Quem for instalar precisa do `uv`. É um passo a mais no README.
- Sem empacotamento, o servidor só funciona se for iniciado a partir de `servidor/`. O comando no `config.yaml` precisa apontar para essa pasta, e isso se liga à dúvida em aberto sobre o caminho depois que o perfil é instalado em outro lugar.
- Dois ambientes Python na mesma máquina, com versões que podem divergir.

## Mudaria quando

- O perfil instalado em outra pasta não achar o servidor (conferir na etapa 2). A saída provável é empacotar o servidor e instalar como comando.
- Uma dependência não tiver versão para Python 3.14.

## Alternativas descartadas

- **`pip` + `requirements.txt`:** sem trava de versões transitivas, e a instalação em pasta limpa fica menos previsível.
- **Instalar as dependências no ambiente do Hermes:** uma atualização do Hermes poderia apagá-las, e os testes passariam a depender dele.
- **Pacote instalável desde já:** build e ponto de entrada para manter antes de existir uma linha de código.
