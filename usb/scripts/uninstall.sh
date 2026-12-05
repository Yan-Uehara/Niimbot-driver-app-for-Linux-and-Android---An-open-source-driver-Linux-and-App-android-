#!/usr/bin/env bash
set -euo pipefail

# Remove o driver CUPS NIIMBOT B1 USB (somente ele).
#   scripts/uninstall.sh                 remove as filas USB (niimbotusb://) e seus trabalhos
#                                        pendentes, o backend, o filtro, o PPD, a regra udev,
#                                        a ferramenta de perfis e o progresso salvo
#   scripts/uninstall.sh --keep-queues   mantém as filas (voltam a imprimir após reinstalar)
#   scripts/uninstall.sh --purge         também apaga a configuração /etc/niimbot-b1-usb
#                                        (seus perfis)
#   --yes                                não pede confirmação
# Lista tudo antes e pergunta antes de remover. Nunca toca no driver Bluetooth LE
# (niimbotble, filas niimbotble://) nem em pacotes do sistema.

usage() { sed -n '4,14p' "$0" | sed 's/^# \{0,1\}//'; }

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

# Files that belong to THIS driver only, by explicit name.
CANDIDATES=(/usr/local/bin/niimbot-b1-usb-profile /etc/udev/rules.d/60-niimbot-b1-usb.rules)
for d in /usr/lib/cups /usr/libexec/cups /usr/local/lib/cups; do
    CANDIDATES+=("$d/backend/niimbotusb" "$d/filter/niimbotb1usb-raster" "$d/filter/niimbotb1usb-pdf")
done
for d in /usr/share/ppd /usr/local/share/ppd /usr/share/cups/model /usr/local/share/cups/model; do
    CANDIDATES+=("$d/Niimbot-B1-USB.ppd")
done
CONF_DIR=/etc/niimbot-b1-usb
SPOOL_TMP=/var/spool/cups/tmp

FILES=()
for f in "${CANDIDATES[@]}"; do
    [[ -e "$f" || -L "$f" ]] && FILES+=("$f")
done
REMOVE_CONF=0
(( PURGE )) && [[ -d "$CONF_DIR" ]] && REMOVE_CONF=1

QUEUES=()
if (( ! KEEP_QUEUES )); then
    while read -r q uri; do
        [[ -n "$q" && "${uri,,}" == niimbotusb:* ]] && QUEUES+=("$q")
    done < <(LC_ALL=C lpstat -v 2>/dev/null | sed -n 's/^device for \([^:]*\): \(.*\)$/\1 \2/p' || true)
fi
PROGRESS=()
for f in "$SPOOL_TMP"/niimbotusb-job* /tmp/niimbotusb-job*; do [[ -e "$f" ]] && PROGRESS+=("$f"); done

if (( ${#FILES[@]} + ${#QUEUES[@]} + ${#PROGRESS[@]} + REMOVE_CONF == 0 )); then
    echo "Nada a remover: nenhum arquivo ou fila do driver NIIMBOT B1 USB encontrado."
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
    lpoptions -x "$q" >/dev/null 2>&1 || true
    if [[ -n "${SUDO_USER:-}" && "$SUDO_USER" != root ]]; then
        sudo -u "$SUDO_USER" lpoptions -x "$q" >/dev/null 2>&1 || true
    fi
    if lpadmin -x "$q"; then echo "Fila removida: $q"; else echo "AVISO: não foi possível remover a fila $q" >&2; fi
done
for f in "${FILES[@]}"; do rm -f -- "$f" && echo "Removido: $f"; done
(( REMOVE_CONF )) && rm -rf -- "$CONF_DIR" && echo "Removido: $CONF_DIR/"
(( ${#PROGRESS[@]} )) && rm -f -- "${PROGRESS[@]}" && echo "Progresso salvo removido"
if command -v udevadm >/dev/null 2>&1; then
    udevadm control --reload-rules >/dev/null 2>&1 || true
fi

if { command -v systemctl >/dev/null 2>&1 && systemctl restart cups >/dev/null 2>&1; } \
   || { command -v rc-service >/dev/null 2>&1 && rc-service cupsd restart >/dev/null 2>&1; } \
   || { command -v service >/dev/null 2>&1 && service cups restart >/dev/null 2>&1; }; then
    :
else
    echo "NOTA: não foi possível reiniciar o CUPS automaticamente; reinicie-o."
fi
echo
echo "Driver NIIMBOT B1 USB removido. O driver Bluetooth LE e os pacotes do sistema não foram tocados."
