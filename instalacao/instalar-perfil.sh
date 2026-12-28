#!/usr/bin/env bash
# Instala (ou reinstala) o perfil Sabor da Maria no Hermes a partir desta pasta.
#
# O Hermes recusa pastas que contenham links simbólicos (como servidor/.venv).
# Por isso a instalação monta uma cópia limpa apenas com os caminhos de `distribution_owned`,
# de forma portável em macOS e Linux (com ou sem .git).
set -euo pipefail

raiz="$(cd "$(dirname "$0")/.." && pwd)"
perfil="$HOME/.hermes/profiles/sabor-da-maria"
copia="$(mktemp -d)"
trap 'rm -rf "$copia"' EXIT

itens=(
  distribution.yaml
  SOUL.md
  config.yaml
  dados
  plugins
  servidor/pyproject.toml
  servidor/uv.lock
  servidor/.python-version
  servidor/sabor
)

for item in "${itens[@]}"; do
  origem="$raiz/$item"
  destino="$copia/$item"
  if [ ! -e "$origem" ]; then
    echo "ERRO: item obrigatório ausente para instalação: $origem" >&2
    exit 1
  fi
  mkdir -p "$(dirname "$destino")"
  cp -R "$origem" "$destino"
done

# Remove artefatos efêmeros e eventuais links simbólicos acidentais.
find "$copia" \( -name "__pycache__" -o -name "*.pyc" -o -name ".DS_Store" -o -type l \) -exec rm -rf {} +

hermes profile install "$copia" --alias --force -y

# As conversas rodam em um processo do Hermes que fica em segundo plano e guarda a configuração
# e o estado do servidor MCP. Sem pará-lo, a próxima conversa ainda usa a versão antiga.
gateway_status="$(hermes gateway status 2>/dev/null || true)"
if printf '%s\n' "$gateway_status" | grep -q "Running manually"; then
  hermes gateway stop
elif ! printf '%s\n' "$gateway_status" | grep -Eqi "not running|inactive|stopped" \
  && printf '%s\n' "$gateway_status" | grep -Eqi "running|active"; then
  echo "AVISO: há um serviço de gateway do Hermes ativo; reinicie-o para carregar o novo perfil/MCP." >&2
fi

# Deixa o ambiente do servidor pronto, para a primeira conversa não esperar o download.
uv sync --project "$perfil/servidor" --no-dev
uv run --directory "$perfil/servidor" --no-dev python -m sabor.servidor_mcp --check

echo
echo "Perfil instalado em $perfil"
if [ ! -f "$perfil/.env" ]; then
  echo "Falta a chave do modelo: copie $perfil/.env.EXAMPLE para $perfil/.env e preencha."
fi
