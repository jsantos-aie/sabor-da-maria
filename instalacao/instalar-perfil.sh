#!/usr/bin/env bash
# Instala (ou reinstala) o perfil Sabor da Maria no Hermes a partir desta pasta.
#
# O Hermes recusa uma pasta que tenha links simbólicos, e o servidor/.venv tem vários.
# Por isso a instalação parte de uma cópia limpa: os arquivos que o Git conhece, mais os
# novos que ainda não foram ignorados. O que está no .gitignore fica de fora.
set -euo pipefail

raiz="$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
perfil="$HOME/.hermes/profiles/sabor-da-maria"
copia="$(mktemp -d)"
trap 'rm -rf "$copia"' EXIT

git -C "$raiz" ls-files -co --exclude-standard -z \
  | tar -C "$raiz" --null --ignore-failed-read -T - -cf - \
  | tar -C "$copia" -xf -

hermes profile install "$copia" --alias --force -y

# As conversas rodam em um processo do Hermes que fica em segundo plano e guarda a configuração
# e o estado do servidor MCP. Sem pará-lo, a próxima conversa ainda usa a versão antiga.
# Só é parado o processo avulso; um serviço instalado (hermes gateway install) fica como está.
gateway_status="$(hermes gateway status 2>/dev/null || true)"
if printf '%s\n' "$gateway_status" | grep -q "Running manually"; then
  hermes gateway stop
fi

# Deixa o ambiente do servidor pronto, para a primeira conversa não esperar o download.
uv sync --project "$perfil/servidor" --no-dev
uv run --directory "$perfil/servidor" --no-dev python -m sabor.servidor_mcp --check

echo
echo "Perfil instalado em $perfil"
if [ ! -f "$perfil/.env" ]; then
  echo "Falta a chave do modelo: copie $perfil/.env.EXAMPLE para $perfil/.env e preencha."
fi
