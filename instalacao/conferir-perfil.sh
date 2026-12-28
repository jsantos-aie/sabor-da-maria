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
ligadas="$(sabor-da-maria tools list | grep -E '^[[:space:]]*✓' || true)"
if ! printf '%s\n' "$ligadas" | grep -Eq '^[[:space:]]*✓[[:space:]]+enabled[[:space:]]+web([[:space:]]|$)'; then
  echo "$ligadas"
  echo "ERRO: o toolset 'web' não está ligado. O perfil deve ter 'sabor' e 'web'."
  exit 1
fi
outras="$(printf '%s\n' "$ligadas" | grep -Ev '^[[:space:]]*✓[[:space:]]+enabled[[:space:]]+web([[:space:]]|$)' | grep -E '[^[:space:]]' || true)"
if [ -n "$outras" ]; then
  echo "$outras"
  echo "ERRO: há ferramenta nativa extra ligada além de 'web'. O perfil só deve ter 'sabor' e 'web'."
  exit 1
fi
echo "Apenas 'web' (busca e leitura de páginas) + servidor MCP 'sabor'."

echo
echo "== Plugin de guardrail financeiro"
plugins_plain="$(sabor-da-maria plugins list --plain --no-bundled 2>/dev/null || true)"
if ! printf '%s\n' "$plugins_plain" | grep -Eq '^enabled[[:space:]]+.*[[:space:]]guardrail-financeiro$'; then
  echo "$plugins_plain"
  echo "ERRO: plugin 'guardrail-financeiro' não está instalado e habilitado no perfil."
  exit 1
fi
echo "OK: plugin 'guardrail-financeiro' habilitado."
