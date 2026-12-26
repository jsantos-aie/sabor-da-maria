#!/usr/bin/env bash
# Confere o perfil instalado: o servidor MCP responde e nenhuma ferramenta do Hermes está ligada.
set -euo pipefail

echo "== Servidor MCP"
sabor-da-maria mcp test sabor

echo
echo "== Ferramentas do Hermes ligadas na conversa"
ligadas="$(sabor-da-maria tools list | grep -E '^\s*✓' || true)"
if [ -n "$ligadas" ]; then
  echo "$ligadas"
  echo "ERRO: há ferramenta do Hermes ligada. O perfil só deve ter o servidor 'sabor'."
  exit 1
fi
echo "Nenhuma. O agente só tem as ferramentas do servidor 'sabor'."
