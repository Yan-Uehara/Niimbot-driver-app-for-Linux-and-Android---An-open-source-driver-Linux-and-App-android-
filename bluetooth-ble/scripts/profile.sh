#!/usr/bin/env bash
set -euo pipefail

# Perfis de mídia da NIIMBOT B1 — driver Bluetooth LE.
# Instalado como: niimbot-b1-ble-profile
#
#   niimbot-b1-ble-profile                    mostra o perfil atual de cada fila
#   niimbot-b1-ble-profile list               lista os perfis disponíveis
#   niimbot-b1-ble-profile standard           etiquetas 50 x 30 mm com intervalos (padrão)
#   niimbot-b1-ble-profile continuous         papel contínuo 50 x 150 mm
#   niimbot-b1-ble-profile PERFIL --queue FILA   só nesta fila (padrão: todas as filas BLE)
#
# Aplicar um perfil grava os padrões da fila no CUPS (lpadmin): continuam
# valendo depois de reiniciar o CUPS ou o computador, até aplicar outro perfil.
# Só as opções do perfil mudam; o resto das configurações fica como está.
# Os perfis ficam em /etc/niimbot-b1-ble/profiles.conf (editável).
# Sinônimos: padrao = standard, continuo = continuous.

DRIVER_NAME="NIIMBOT B1 Bluetooth LE"
URI_SCHEME="niimbotble"
CONF_SYSTEM="/etc/niimbot-b1-ble/profiles.conf"
HERE="$(cd -- "$(dirname -- "$(readlink -f -- "$0")")" && pwd)"
CONF_PACKAGE="$HERE/../config/profiles.conf"
ALLOWED_KEYS=" PageSize LabelType LengthScale LengthMode StartFeed ContinuousLength Density PrintSpeed "

usage() { sed -n '4,18p' "$0" | sed 's/^# \{0,1\}//'; }

ACTION="show"
QUEUE=""
while (( $# )); do
    case "$1" in
        --queue) QUEUE="${2:?--queue precisa do nome da fila}"; shift ;;
        -h|--help) usage; exit 0 ;;
        -*) echo "Opção desconhecida: $1 (veja --help)" >&2; exit 2 ;;
        *) ACTION="$1" ;;
    esac
    shift
done
case "$ACTION" in
    padrao|padrão) ACTION=standard ;;
    continuo|contínuo) ACTION=continuous ;;
esac

CONF="$CONF_SYSTEM"
[[ -r "$CONF" ]] || CONF="$CONF_PACKAGE"
if [[ ! -r "$CONF" ]]; then
    echo "Arquivo de perfis não encontrado ($CONF_SYSTEM). Reinstale o driver." >&2
    exit 1
fi

# profiles.conf -> PROFILE_NAMES (in order), DESC[name], OPTS[name]="K=V K=V"
declare -a PROFILE_NAMES=()
declare -A DESC=() OPTS=()
section=""
while IFS= read -r raw || [[ -n "$raw" ]]; do
    line="${raw%%#*}"
    line="${line#"${line%%[![:space:]]*}"}"; line="${line%"${line##*[![:space:]]}"}"
    [[ -z "$line" ]] && continue
    if [[ "$line" =~ ^\[([A-Za-z0-9_-]+)\]$ ]]; then
        section="${BASH_REMATCH[1]}"
        PROFILE_NAMES+=("$section"); DESC[$section]=""; OPTS[$section]=""
        continue
    fi
    [[ -n "$section" && "$line" == *=* ]] || continue
    key="${line%%=*}"; value="${line#*=}"
    key="${key%"${key##*[![:space:]]}"}"; value="${value#"${value%%[![:space:]]*}"}"
    if [[ "$key" == description ]]; then
        DESC[$section]="$value"
    elif [[ "$ALLOWED_KEYS" == *" $key "* && "$value" =~ ^[A-Za-z0-9._-]+$ ]]; then
        OPTS[$section]+="$key=$value "
    else
        echo "Aviso: $CONF, perfil [$section]: '$key=$value' ignorado (opção não permitida)." >&2
    fi
done < "$CONF"

mapfile -t QUEUES < <(LC_ALL=C lpstat -v 2>/dev/null | sed -n "s/^device for \([^:]*\): $URI_SCHEME:.*\$/\1/p" || true)
if [[ -n "$QUEUE" ]]; then
    if [[ " ${QUEUES[*]} " != *" $QUEUE "* ]]; then
        echo "A fila '$QUEUE' não é uma fila do driver $DRIVER_NAME." >&2
        exit 1
    fi
    QUEUES=("$QUEUE")
fi

current() {  # queue option -> current default choice
    LC_ALL=C lpoptions -p "$1" -l 2>/dev/null | sed -n "s/^$2\/[^:]*: .*\*\([^ ]*\).*\$/\1/p"
}
has_choice() {  # queue option choice
    LC_ALL=C lpoptions -p "$1" -l 2>/dev/null | grep "^$2/" | tr ' ' '\n' | sed 's/^\*//' | grep -qxF -e "$3"
}
matching_profile() {  # queue -> name of the profile its defaults match, or empty
    local q="$1" name kv ok
    for name in "${PROFILE_NAMES[@]}"; do
        ok=1
        for kv in ${OPTS[$name]}; do
            [[ "$(current "$q" "${kv%%=*}")" == "${kv#*=}" ]] || { ok=0; break; }
        done
        if (( ok )); then echo "$name"; return 0; fi
    done
    return 0
}

case "$ACTION" in
    list)
        for name in "${PROFILE_NAMES[@]}"; do
            printf '%-12s %s\n' "$name" "${DESC[$name]}"
            printf '%-12s %s\n' "" "${OPTS[$name]}"
        done
        exit 0 ;;
    show)
        if (( ${#QUEUES[@]} == 0 )); then
            echo "Nenhuma fila do driver $DRIVER_NAME. Adicione a impressora primeiro."
            exit 1
        fi
        for q in "${QUEUES[@]}"; do
            p="$(matching_profile "$q")"
            echo "Fila $q: perfil ${p:-personalizado (nenhum perfil corresponde)}"
            for k in PageSize LabelType LengthScale LengthMode StartFeed; do
                v="$(current "$q" "$k")"
                [[ -n "$v" ]] && printf '  %-12s %s\n' "$k" "$v"
            done
        done
        exit 0 ;;
esac

if [[ -z "${OPTS[$ACTION]+x}" ]]; then
    echo "Perfil desconhecido: $ACTION. Perfis disponíveis: ${PROFILE_NAMES[*]}" >&2
    exit 2
fi
if (( ${#QUEUES[@]} == 0 )); then
    echo "Nenhuma fila do driver $DRIVER_NAME. Adicione a impressora primeiro." >&2
    exit 1
fi
if [[ $EUID -eq 0 ]]; then SUDO=(); else SUDO=(sudo); fi

for q in "${QUEUES[@]}"; do
    args=()
    for kv in ${OPTS[$ACTION]}; do
        if has_choice "$q" "${kv%%=*}" "${kv#*=}"; then
            args+=(-o "$kv")
        else
            echo "Aviso: fila $q não aceita ${kv}; essa opção do perfil foi ignorada." >&2
        fi
    done
    (( ${#args[@]} )) || continue
    "${SUDO[@]}" lpadmin -p "$q" "${args[@]}"
    # Personal defaults (lpoptions of the user running this) would override
    # the queue's: drop those of the profile's options.
    user="${SUDO_USER:-$(id -un)}"
    for kv in ${OPTS[$ACTION]}; do
        if [[ "$user" != root && $EUID -eq 0 ]]; then
            sudo -u "$user" lpoptions -p "$q" -r "${kv%%=*}" >/dev/null 2>&1 || true
        else
            lpoptions -p "$q" -r "${kv%%=*}" >/dev/null 2>&1 || true
        fi
    done
    echo "Fila $q: perfil '$ACTION' aplicado (${DESC[$ACTION]})."
    echo "  ${OPTS[$ACTION]}"
done
