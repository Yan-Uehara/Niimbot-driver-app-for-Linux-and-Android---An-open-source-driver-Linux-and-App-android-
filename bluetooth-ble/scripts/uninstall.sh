#!/usr/bin/env bash
set -euo pipefail

# Remove o driver CUPS NIIMBOT B1 Bluetooth LE (somente ele).
#   scripts/uninstall.sh                 remove as filas BLE (niimbotble://) e seus trabalhos
#                                        pendentes, o backend, o filtro, o PPD, a ferramenta
#                                        de perfis e o progresso salvo de trabalhos
#   scripts/uninstall.sh --keep-queues   mantém as filas (voltam a imprimir após reinstalar)
#   scripts/uninstall.sh --purge         também apaga a configuração /etc/niimbot-b1-ble
#                                        (seus perfis) e nomes de arquivos de versões antigas
#   --yes                                não pede confirmação
# Lista tudo antes e pergunta antes de remover. Nunca toca no driver USB
# (niimbotusb, filas niimbotusb://, regras udev) nem em pacotes do sistema
# (cups, bluez, python-bleak).

usage() { sed -n '4,15p' "$0" | sed 's/^# \{0,1\}//'; }

KEEP_QUEUES=0
PURGE=0
YES=0
ARGS=("$@")
for arg in "$@"; do
    case "$arg" in
        --keep-queues) KEEP_QUEUES=1 ;;
        --purge) PURGE=1 ;;
        --yes|-y) YES=1 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Opção desconhecida: $arg (veja --help)" >&2; exit 2 ;;
    esac
done
if [[ $EUID -ne 0 ]]; then
    exec sudo "$0" "${ARGS[@]}"
fi

SCRIPTS="$(cd -- "$(dirname -- "$0")" && pwd)"
ROOT="$(cd -- "$SCRIPTS/.." && pwd)"

# Files that belong to THIS driver only (current and older versions). Names
# are explicit: nothing is matched by pattern, so the USB driver
# (niimbotusb, niimbotb1usb-raster, Niimbot-B1-USB.ppd) is never touched.
CUPS_DIRS=(/usr/lib/cups /usr/libexec/cups /usr/local/lib/cups)
PPD_DIRS=(/usr/share/ppd /usr/local/share/ppd /usr/share/cups/model /usr/local/share/cups/model)
CANDIDATES=(/usr/local/bin/niimbot-b1-ble-profile)
for d in "${CUPS_DIRS[@]}"; do
    CANDIDATES+=("$d/backend/niimbotble" "$d/filter/niimbotb1-raster" "$d/filter/niimbotb1-pdf")
done
for d in "${PPD_DIRS[@]}"; do
    CANDIDATES+=("$d/Niimbot-B1-BLE.ppd" "$d/Niimbot-B1-BLE-50x30.ppd")
done
CONF_DIR=/etc/niimbot-b1-ble
SPOOL_TMP=/var/spool/cups/tmp

FILES=()
for f in "${CANDIDATES[@]}"; do
    [[ -e "$f" || -L "$f" ]] && FILES+=("$f")
done
REMOVE_CONF=0
(( PURGE )) && [[ -d "$CONF_DIR" ]] && REMOVE_CONF=1

# Printer queues of this driver: device URI niimbotble://
QUEUES=()
if (( ! KEEP_QUEUES )); then
    while read -r q uri; do
        [[ -n "$q" && "${uri,,}" == niimbotble:* ]] && QUEUES+=("$q")
    done < <(LC_ALL=C lpstat -v 2>/dev/null | sed -n 's/^device for \([^:]*\): \(.*\)$/\1 \2/p' || true)
fi

PROGRESS=()
for f in "$SPOOL_TMP"/niimbotble-job* /tmp/niimbotble-job*; do [[ -e "$f" ]] && PROGRESS+=("$f"); done
BUILD_DIR=""
[[ -d "$ROOT/build" ]] && BUILD_DIR="$ROOT/build"   # left by installers up to 0.2.7

if (( ${#FILES[@]} + ${#QUEUES[@]} + ${#PROGRESS[@]} + REMOVE_CONF == 0 )) && [[ -z "$BUILD_DIR" ]]; then
    echo "Nada a remover: nenhum arquivo ou fila do driver NIIMBOT B1 Bluetooth LE encontrado."
    [[ -d "$CONF_DIR" ]] && echo "(A configuração $CONF_DIR foi mantida; use --purge para apagá-la.)"
    exit 0
fi

echo "Será removido:"
if (( ${#QUEUES[@]} )); then
    echo "  Filas de impressão (e seus trabalhos pendentes):"
    printf '    %s\n' "${QUEUES[@]}"
fi
if (( ${#FILES[@]} )); then
    echo "  Arquivos do driver:"
    printf '    %s\n' "${FILES[@]}"
fi
(( REMOVE_CONF )) && echo "  Configuração e perfis: $CONF_DIR/"
(( ${#PROGRESS[@]} )) && echo "  Progresso salvo de trabalhos: ${#PROGRESS[@]} arquivo(s)"
[[ -n "$BUILD_DIR" ]] && echo "  Pasta de compilação antiga: $BUILD_DIR"
(( KEEP_QUEUES )) && echo "  (as filas de impressão são mantidas)"
(( ! PURGE )) && [[ -d "$CONF_DIR" ]] && echo "  (a configuração $CONF_DIR é mantida; --purge a apaga)"
echo

if (( ! YES )); then
    if [[ ! -t 0 ]]; then
        echo "Sem terminal para confirmar: rode de novo com --yes." >&2
        exit 3
    fi
    read -r -p "Remover tudo isso? [s/N] " answer
    if [[ ! "$answer" =~ ^[sSyY] ]]; then
        echo "Nada foi removido."
        exit 3
    fi
fi

for q in "${QUEUES[@]}"; do
    # Saved per-user/system options for the queue go first (lpoptions needs it).
    lpoptions -x "$q" >/dev/null 2>&1 || true
    if [[ -n "${SUDO_USER:-}" && "$SUDO_USER" != root ]]; then
        sudo -u "$SUDO_USER" lpoptions -x "$q" >/dev/null 2>&1 || true
    fi
    if lpadmin -x "$q"; then echo "Fila removida: $q"; else echo "AVISO: não foi possível remover a fila $q" >&2; fi
done
for f in "${FILES[@]}"; do rm -f -- "$f" && echo "Removido: $f"; done
(( REMOVE_CONF )) && rm -rf -- "$CONF_DIR" && echo "Removido: $CONF_DIR/"
(( ${#PROGRESS[@]} )) && rm -f -- "${PROGRESS[@]}" && echo "Progresso salvo removido"
[[ -n "$BUILD_DIR" ]] && rm -rf -- "$BUILD_DIR" && echo "Removido: $BUILD_DIR"

if { command -v systemctl >/dev/null 2>&1 && systemctl restart cups >/dev/null 2>&1; } \
   || { command -v rc-service >/dev/null 2>&1 && rc-service cupsd restart >/dev/null 2>&1; } \
   || { command -v service >/dev/null 2>&1 && service cups restart >/dev/null 2>&1; }; then
    :
else
    echo "NOTA: não foi possível reiniciar o CUPS automaticamente; reinicie-o."
fi
echo
echo "Driver NIIMBOT B1 Bluetooth LE removido. O driver USB e os pacotes do sistema não foram tocados."
