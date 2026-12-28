#!/usr/bin/env bash
# Entrada segura: valida ambiente e conexão MCP antes de abrir a conversa no Hermes.
set -euo pipefail

perfil="$HOME/.hermes/profiles/sabor-da-maria"
servidor="$perfil/servidor"
log_startup="$perfil/local/mcp_startup.log"
env_file="$perfil/.env"

if ! command -v uv >/dev/null 2>&1; then
  echo "ERRO: 'uv' não encontrado no PATH. Instale o uv antes de continuar." >&2
  exit 1
fi

if ! command -v sabor-da-maria >/dev/null 2>&1; then
  echo "ERRO: comando 'sabor-da-maria' não encontrado no PATH. Rode ./instalacao/instalar-perfil.sh." >&2
  exit 1
fi

if [ ! -d "$servidor" ]; then
  echo "ERRO: perfil não instalado em $servidor. Rode ./instalacao/instalar-perfil.sh." >&2
  exit 1
fi

# Carrega somente variáveis SABOR_* do .env do perfil (sem eval/source), se não estiverem no ambiente.
if [ -f "$env_file" ]; then
  while IFS='=' read -r chave valor || [ -n "$chave" ]; do
    chave="$(printf '%s' "$chave" | tr -d '[:space:]')"
    case "$chave" in
      SABOR_PLANILHA|SABOR_BANCO|SABOR_ORCAMENTO)
        if [ -z "${!chave+x}" ]; then
          valor="${valor%\"}"
          valor="${valor#\"}"
          valor="${valor%\'}"
          valor="${valor#\'}"
          export "$chave=$valor"
        fi
        ;;
    esac
  done < "$env_file"
fi

if ! uv run --directory "$servidor" --no-dev python -m sabor.servidor_mcp --check >/dev/null; then
  echo "ERRO: preflight do servidor MCP falhou. Corrija a causa acima antes de conversar." >&2
  exit 1
fi

if ! teste_mcp="$(sabor-da-maria mcp test sabor 2>&1)"; then
  echo "ERRO: o Hermes não conseguiu iniciar o servidor MCP 'sabor'." >&2
  echo "$teste_mcp" >&2
  if [ -f "$log_startup" ]; then
    echo "--- Últimas linhas de $log_startup ---" >&2
    tail -n 10 "$log_startup" >&2
  fi
  echo "Diagnóstico completo: ./instalacao/conferir-perfil.sh" >&2
  exit 1
fi

exec sabor-da-maria "$@"
