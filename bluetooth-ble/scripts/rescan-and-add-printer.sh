#!/usr/bin/env bash
set -euo pipefail

# Scan for nearby NIIMBOT printers and create/update/recover a CUPS queue.
#
#   scripts/rescan-and-add-printer.sh          interactive: rescan and pick a printer
#   scripts/rescan-and-add-printer.sh --auto   unattended (same as scripts/auto-add-printer.sh):
#       - no NIIMBOT queue yet: scan (with retries) and create it
#       - queue paused (e.g. stopped by an older driver after a lost
#         connection): rescan and resume it once the printer is reachable
#       - queue fine: nothing to do
# Options:
#   --queue NAME   CUPS queue name (default: Niimbot_B1)
#   --tries N      scan attempts in --auto mode (default: 3)
#   -h, --help     show this help
#
# The MAC is shown in colon form (AA:BB:CC:DD:EE:FF). CUPS gets a hyphenated
# URI (niimbotble://AA-BB-CC-DD-EE-FF), because CUPS rejects colons in that
# position; the backend converts it back to colons for Bleak/BlueZ.
# Every NIIMBOT queue gets printer-error-policy=retry-job, so an unexpected
# failure never pauses the queue.

usage() { sed -n '4,15p' "$0" | sed 's/^# \{0,1\}//'; }

MODE=interactive
QUEUE=""
TRIES=3
ARGS=("$@")
while (( $# )); do
    case "$1" in
        --auto) MODE=auto ;;
        --queue) QUEUE="${2:?--queue needs a name}"; shift ;;
        --tries) TRIES="${2:?--tries needs a number}"; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1 (try --help)" >&2; exit 2 ;;
    esac
    shift
done
[[ "$TRIES" =~ ^[1-9][0-9]*$ ]] || { echo "--tries must be a positive number" >&2; exit 2; }

if [[ $EUID -ne 0 ]]; then
    exec sudo "$0" "${ARGS[@]}"
fi

BACKEND="${NIIMBOT_BACKEND:-/usr/lib/cups/backend/niimbotble}"
PPD="${NIIMBOT_PPD:-/usr/share/ppd/Niimbot-B1-BLE.ppd}"
DEFAULT_QUEUE="Niimbot_B1"
if [[ ! -x "$BACKEND" ]]; then
    echo "Backend not found: $BACKEND"
    echo "Install the driver first with scripts/install.sh"
    exit 1
fi
if [[ ! -f "$PPD" ]]; then
    echo "PPD not found: $PPD"
    echo "Install the driver first with scripts/install.sh"
    exit 1
fi

# "QUEUE URI" for every existing queue that uses the niimbotble backend.
niimbot_queues() {
    LC_ALL=C lpstat -v 2>/dev/null | sed -n 's/^device for \([^:]*\): \(niimbotble:.*\)$/\1 \2/p' || true
}
queue_exists() { LC_ALL=C lpstat -v "$1" >/dev/null 2>&1; }
queue_paused() { LC_ALL=C lpstat -p "$1" 2>/dev/null | head -n1 | grep -q ' disabled since'; }
set_retry_policy() { lpadmin -p "$1" -o printer-error-policy=retry-job >/dev/null 2>&1 || true; }
ppd_defaults() {  # "Option=Choice" for every PPD option of a queue
    LC_ALL=C lpoptions -p "$1" -l 2>/dev/null | sed -n 's/^\([^/:]*\)[^:]*: .*\*\([^ ]*\).*$/\1=\2/p'
}
ppd_has_choice() {  # queue option choice
    LC_ALL=C lpoptions -p "$1" -l 2>/dev/null | grep "^$2/" | tr ' ' '\n' | sed 's/^\*//' | grep -qxF -e "$3"
}
uri_mac() {  # niimbotble://08-06-04-5a-c0-23/ -> 08:06:04:5A:C0:23
    local m="${1#niimbotble://}"; m="${m%/}"; m="${m^^}"; echo "${m//-/:}"
}

SCAN_OUTPUT="$(mktemp)"
SCAN_LOG="$(mktemp)"
trap 'rm -f "$SCAN_OUTPUT" "$SCAN_LOG"' EXIT
DEVICES=()

scan() {
    DEVICES=()
    if ! "$BACKEND" >"$SCAN_OUTPUT" 2>"$SCAN_LOG"; then
        echo "Bluetooth scan failed. Check that Bluetooth is enabled and try again."
        cat "$SCAN_LOG" "$SCAN_OUTPUT"
        exit 1
    fi
    # Accept hyphenated (0.2.3+) and colon (0.2.4/0.2.5) discovery output.
    local re='niimbotble://([0-9A-Fa-f]{2}([:-][0-9A-Fa-f]{2}){5})[[:space:]]+"([^"]*)"'
    local line mac name seen=" "
    while IFS= read -r line; do
        if [[ $line =~ $re ]]; then
            mac="${BASH_REMATCH[1]^^}"; mac="${mac//-/:}"
            name="${BASH_REMATCH[3]}"
            [[ "$seen" == *" $mac "* ]] && continue
            seen+="$mac "
            DEVICES+=("$mac|$name")
        fi
    done <"$SCAN_OUTPUT"
}

found_mac() {  # is MAC among the scanned devices?
    local d
    for d in "${DEVICES[@]}"; do [[ "${d%%|*}" == "$1" ]] && return 0; done
    return 1
}

scan_with_retries() {  # optional MAC: stop early once that printer is seen
    local attempt
    for (( attempt = 1; attempt <= TRIES; attempt++ )); do
        echo "Scanning for NIIMBOT printers (attempt $attempt/$TRIES)..."
        scan
        if [[ -n "${1:-}" ]]; then found_mac "$1" && return 0
        else (( ${#DEVICES[@]} > 0 )) && return 0; fi
        if (( attempt < TRIES )); then
            echo "Printer not found. Wake it (press its power button) and keep it nearby..."
            sleep 3
        fi
    done
    return 1
}

# ---- --auto with existing queue(s): keep them healthy -------------------------
if [[ "$MODE" == auto ]]; then
    EXISTING="$(niimbot_queues)"
    if [[ -n "$EXISTING" ]]; then
        PAUSED=()
        while read -r q uri; do
            set_retry_policy "$q"
            queue_paused "$q" && PAUSED+=("$q $uri")
        done <<<"$EXISTING"
        if (( ${#PAUSED[@]} == 0 )); then
            echo "NIIMBOT queue already configured and active; nothing to do:"
            echo "$EXISTING" | sed 's/^/  /'
            echo "(Jobs wait for the printer and reconnect by themselves. To add another"
            echo " printer or rescan, run scripts/rescan-and-add-printer.sh)"
            exit 0
        fi
        rc=0
        for entry in "${PAUSED[@]}"; do
            q="${entry%% *}"; mac="$(uri_mac "${entry#* }")"
            echo "Queue '$q' is paused. Checking whether its printer ($mac) is reachable again..."
            if scan_with_retries "$mac"; then
                cupsenable "$q"
                cupsaccept "$q" 2>/dev/null || true
                echo "Printer found: queue '$q' resumed; its pending jobs print now."
            else
                echo "Printer $mac not found; queue '$q' stays paused. Wake the printer and run this again."
                rc=1
            fi
        done
        exit $rc
    fi
fi

# ---- find a printer and create/update its queue -------------------------------
if [[ "$MODE" == auto ]]; then
    scan_with_retries || true
else
    echo "Scanning for NIIMBOT printers (this can take several seconds)..."
    scan
fi

if (( ${#DEVICES[@]} == 0 )); then
    echo "No NIIMBOT printer found."
    echo "Wake the printer, keep it nearby, and run this script again."
    exit 1
fi

echo
echo "Found printer(s):"
for i in "${!DEVICES[@]}"; do
    IFS='|' read -r mac name <<<"${DEVICES[$i]}"
    printf '  %d) %-17s %s\n' "$((i+1))" "$mac" "$name"
done
echo

choice=1
if [[ "$MODE" == interactive ]] || (( ${#DEVICES[@]} > 1 )); then
    if [[ ! -t 0 ]]; then
        if (( ${#DEVICES[@]} > 1 )); then
            echo "More than one printer found; run scripts/rescan-and-add-printer.sh in a terminal to choose."
        else
            echo "No terminal to ask in; use scripts/auto-add-printer.sh for unattended setup."
        fi
        exit 1
    fi
    read -r -p "Select printer [1-${#DEVICES[@]}] (default 1): " choice
    choice="${choice:-1}"
    if ! [[ "$choice" =~ ^[0-9]+$ ]] || (( choice < 1 || choice > ${#DEVICES[@]} )); then
        echo "Invalid selection."
        exit 1
    fi
fi

IFS='|' read -r MAC NAME <<<"${DEVICES[$((choice-1))]}"
# Convert colon-separated Bluetooth MAC to the hyphen-separated CUPS URI.
URI_MAC="${MAC//:/-}"
URI="niimbotble://$URI_MAC"

# If this printer already has a queue (hyphen or colon URI), update that one
# instead of creating a duplicate.
SAME_PRINTER_QUEUE="$(niimbot_queues | while read -r q uri; do
    [[ "$(uri_mac "$uri")" == "$MAC" ]] && { echo "$q"; break; }; done || true)"

if [[ -z "$QUEUE" ]]; then
    if [[ -n "$SAME_PRINTER_QUEUE" ]]; then
        DEFAULT="$SAME_PRINTER_QUEUE"
    else
        DEFAULT="$DEFAULT_QUEUE"
        # Never suggest (or, in auto mode, take over) a queue name that already
        # belongs to another printer.
        n=2
        while queue_exists "$DEFAULT"; do DEFAULT="${DEFAULT_QUEUE}_$n"; n=$((n+1)); done
    fi
    if [[ "$MODE" == interactive ]]; then
        read -r -p "CUPS queue name [$DEFAULT]: " QUEUE
    fi
    QUEUE="${QUEUE:-$DEFAULT}"
fi
QUEUE="${QUEUE//[^a-zA-Z0-9_.-]/_}"

echo "Adding/updating queue '$QUEUE' for $NAME ($MAC)..."
# Setting the PPD resets a queue's default options: keep the existing ones.
OLD_DEFAULTS=""
queue_exists "$QUEUE" && OLD_DEFAULTS="$(ppd_defaults "$QUEUE")"
lpadmin -p "$QUEUE" -E -v "$URI" -P "$PPD" -o printer-error-policy=retry-job
while IFS='=' read -r opt choice; do
    [[ -n "$opt" ]] || continue
    ppd_has_choice "$QUEUE" "$opt" "$choice" && lpadmin -p "$QUEUE" -o "$opt=$choice" >/dev/null 2>&1 || true
done <<<"$OLD_DEFAULTS"
cupsenable "$QUEUE" 2>/dev/null || true
cupsaccept "$QUEUE" 2>/dev/null || true
echo
echo "Printer queue configured:"
lpstat -v "$QUEUE"
echo "You can now print to '$QUEUE'."
