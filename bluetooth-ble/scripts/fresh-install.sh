#!/usr/bin/env bash
set -euo pipefail

# Instalação limpa do driver Bluetooth LE: remove tudo deste driver (versões
# antigas incluídas: filas niimbotble://, backend, filtro, PPDs, perfis,
# progresso salvo) e instala esta versão do zero, adicionando a impressora.
#   scripts/fresh-install.sh                    pergunta antes de remover
#   scripts/fresh-install.sh --yes              sem confirmação
#   scripts/fresh-install.sh --no-add-printer   não procura/adiciona a impressora no fim
# O driver USB não é tocado. A fila nova começa com o perfil Standard.

YES=()
INSTALL_ARGS=()
for arg in "$@"; do
    case "$arg" in
        --yes|-y) YES=(--yes) ;;
        --no-add-printer) INSTALL_ARGS+=(--no-add-printer) ;;
        -h|--help) sed -n '4,11p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Opção desconhecida: $arg (veja --help)" >&2; exit 2 ;;
    esac
done

SCRIPTS="$(cd -- "$(dirname -- "$0")" && pwd)"

echo "=== Passo 1/2: removendo o driver Bluetooth LE (todas as versões)"
if ! "$SCRIPTS/uninstall.sh" --purge "${YES[@]}"; then
    echo "Instalação limpa cancelada; nada foi instalado."
    exit 1
fi
echo
echo "=== Passo 2/2: instalando"
"$SCRIPTS/install.sh" "${INSTALL_ARGS[@]}"
