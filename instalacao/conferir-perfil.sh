#!/usr/bin/env bash
# Confere o perfil instalado: o servidor MCP responde e apenas o toolset nativo 'web' está ligado.
set -euo pipefail

echo "== Preflight do servidor MCP"
uv run --directory "$HOME/.hermes/profiles/sabor-da-maria/servidor" --no-dev python -m sabor.servidor_mcp --check

echo
echo "== Servidor MCP"
sabor-da-maria mcp test sabor

echo
echo "== Ferramentas do Hermes ligadas na conversa"
ligadas="$(sabor-da-maria tools list | grep -E '^\s*✓' || true)"
if ! printf '%s\n' "$ligadas" | grep -Eq '^\s*✓\s+enabled\s+web\b'; then
  echo "$ligadas"
  echo "ERRO: o toolset 'web' não está ligado. O perfil deve ter 'sabor' e 'web'."
  exit 1
fi
outras="$(printf '%s\n' "$ligadas" | grep -Ev '^\s*✓\s+enabled\s+web\b' | grep -E '\S' || true)"
if [ -n "$outras" ]; then
  echo "$outras"
  echo "ERRO: há ferramenta nativa extra ligada além de 'web'. O perfil só deve ter 'sabor' e 'web'."
  exit 1
fi
echo "Apenas 'web' (busca e leitura de páginas) + servidor MCP 'sabor'."
