#!/usr/bin/env bash
set -euo pipefail

# Procura a NIIMBOT B1 conectada por USB e cria (ou atualiza) a fila CUPS.
#   scripts/add-printer.sh                 interativo: mostra as B1 encontradas e pergunta
#   scripts/add-printer.sh --auto          sem perguntas: usa a primeira B1 encontrada
#   scripts/add-printer.sh --queue NOME    nome da fila (padrão: Niimbot_B1_USB)
#   scripts/add-printer.sh --any           cria a fila mesmo sem a impressora conectada
#                                          (URI niimbotusb://B1 = primeira B1 que aparecer)
# A fila nova começa com o perfil Standard (etiquetas 50 x 30 mm com intervalos).
# Uma fila que já existe mantém as configurações dela.

usage() { sed -n '4,12p' "$0" | sed 's/^# \{0,1\}//'; }

AUTO=0
ANY=0
QUEUE=""
ARGS=("$@")
while (( $# )); do
    case "$1" in
        --auto) AUTO=1 ;;
        --any) ANY=1 ;;
        --queue) QUEUE="${2:?--queue precisa de um nome}"; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Opção desconhecida: $1 (veja --help)" >&2; exit 2 ;;
    esac
    shift
done
if [[ $EUID -ne 0 ]]; then
    exec sudo "$0" "${ARGS[@]}"
fi

BACKEND="${NIIMBOT_BACKEND:-/usr/lib/cups/backend/niimbotusb}"
PPD="${NIIMBOT_PPD:-/usr/share/ppd/Niimbot-B1-USB.ppd}"
DEFAULT_QUEUE="Niimbot_B1_USB"
[[ -x "$BACKEND" && -f "$PPD" ]] || { echo "Driver USB não instalado. Rode primeiro scripts/install.sh"; exit 1; }
if [[ -n "$QUEUE" && ! "$QUEUE" =~ ^[A-Za-z0-9_.-]+$ ]]; then
    echo "Nome de fila inválido: use letras, números, _ . ou -" >&2
    exit 2
fi

# "direct URI "make model" "info" ..." lines from the backend's discovery
mapfile -t FOUND < <("$BACKEND" 2>/dev/null | sed -n 's/^direct \(niimbotusb:[^ ]*\) "[^"]*" "\([^"]*\)".*$/\1 \2/p')

URI=""
if (( ${#FOUND[@]} == 0 )); then
    echo "Nenhuma NIIMBOT B1 encontrada na USB."
    echo "Verifique: impressora ligada, cabo de DADOS (alguns cabos só carregam), e rode"
    echo "  $(dirname -- "$0")/inspect-usb.sh"
    if (( ANY )); then
        URI="niimbotusb://B1"
    elif (( ! AUTO )) && [[ -t 0 ]]; then
        read -r -p "Criar a fila mesmo assim (usará a primeira B1 que for conectada)? [s/N] " a
        [[ "$a" =~ ^[sSyY] ]] && URI="niimbotusb://B1"
    fi
    [[ -n "$URI" ]] || exit 1
elif (( ${#FOUND[@]} == 1 || AUTO )); then
    URI="${FOUND[0]%% *}"
    echo "Encontrada: ${FOUND[0]#* }"
else
    echo "Impressoras NIIMBOT B1 encontradas na USB:"
    for i in "${!FOUND[@]}"; do echo "  $((i + 1))) ${FOUND[$i]#* }   [${FOUND[$i]%% *}]"; done
    read -r -p "Qual delas? [1] " n
    n="${n:-1}"
    [[ "$n" =~ ^[0-9]+$ ]] && (( n >= 1 && n <= ${#FOUND[@]} )) || { echo "Escolha inválida."; exit 1; }
    URI="${FOUND[$((n - 1))]%% *}"
fi

# Queue name: the one given, the queue already using this URI, or the default
# (made unique so another printer's queue is never taken over).
EXISTING="$(LC_ALL=C lpstat -v 2>/dev/null | awk -v u="$URI" '$NF == u { sub(/:$/, "", $3); print $3; exit }')"
if [[ -z "$QUEUE" ]]; then
    if [[ -n "$EXISTING" ]]; then
        QUEUE="$EXISTING"
    else
        QUEUE="$DEFAULT_QUEUE"; n=2
        while LC_ALL=C lpstat -v "$QUEUE" >/dev/null 2>&1; do QUEUE="${DEFAULT_QUEUE}_$n"; n=$((n + 1)); done
    fi
fi

if LC_ALL=C lpstat -v "$QUEUE" >/dev/null 2>&1; then
    lpadmin -p "$QUEUE" -E -v "$URI" -o printer-error-policy=retry-job
    echo "Fila '$QUEUE' atualizada: $URI (configurações mantidas)."
else
    lpadmin -p "$QUEUE" -E -v "$URI" -P "$PPD" -o printer-error-policy=retry-job 2>&1 | grep -vi deprecated || true
    lpadmin -p "$QUEUE" -D "NIIMBOT B1 (USB)" -L "USB" >/dev/null 2>&1 || true
    echo "Fila '$QUEUE' criada: $URI (perfil Standard: etiquetas 50 x 30 mm com intervalos)."
fi
cupsenable "$QUEUE" >/dev/null 2>&1 || true
cupsaccept "$QUEUE" >/dev/null 2>&1 || true
echo "Teste: lp -d $QUEUE /usr/share/cups/data/testprint   (ou imprima de qualquer aplicativo)"
