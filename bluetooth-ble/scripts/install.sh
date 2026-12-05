#!/usr/bin/env bash
set -euo pipefail

# Instalador / atualizador do driver CUPS NIIMBOT B1 Bluetooth LE.
#   scripts/install.sh                     compila e instala, atualiza as filas BLE
#                                          existentes e depois procura/adiciona a impressora
#   scripts/install.sh --no-add-printer    compila, instala e atualiza as filas apenas
# Só mexe em arquivos deste driver (niimbotble, niimbotb1-raster, Niimbot-B1-BLE.ppd,
# /etc/niimbot-b1-ble, niimbot-b1-ble-profile): o driver USB, se instalado, não é tocado.
# Para remover versões antigas primeiro: scripts/fresh-install.sh

VERSION="1.3.0"
SCRIPTS="$(cd -- "$(dirname -- "$0")" && pwd)"
ROOT="$(cd -- "$SCRIPTS/.." && pwd)"
BACKEND_DIR="/usr/lib/cups/backend"
FILTER_DIR="/usr/lib/cups/filter"
PPD_DIR="/usr/share/ppd"
PPD_NAME="Niimbot-B1-BLE.ppd"
OLD_PPD_NAMES=("Niimbot-B1-BLE-50x30.ppd")    # name used by 0.2.4 - 0.2.12
CONF_DIR="/etc/niimbot-b1-ble"
PROFILE_TOOL="/usr/local/bin/niimbot-b1-ble-profile"

ADD_PRINTER=1
for arg in "$@"; do
  case "$arg" in
    --no-add-printer) ADD_PRINTER=0 ;;
    -h|--help) sed -n '4,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Opção desconhecida: $arg (veja --help)" >&2; exit 2 ;;
  esac
done

if [[ "${EUID}" -eq 0 ]]; then SUDO=; else SUDO=sudo; fi

if ! command -v cc >/dev/null 2>&1; then
  echo "ERRO: é preciso um compilador C (cc). Instale o gcc (Arch: sudo pacman -S gcc)." >&2
  exit 1
fi
if ! command -v cups-config >/dev/null 2>&1; then
  echo "ERRO: cups-config não encontrado. Instale o CUPS (Arch: sudo pacman -S cups;" >&2
  echo "Debian/Ubuntu: sudo apt install libcups2-dev)." >&2
  exit 1
fi
# Pick the Python CUPS will run the backend with, checked the way CUPS runs it
# (-I: no PYTHONPATH, no per-user site-packages). The backend's own first line
# (/usr/bin/python, Arch/CachyOS) comes first; Debian/Ubuntu/Fedora often have
# only /usr/bin/python3, so that is tried next and written into the installed
# backend's first line.
SHEBANG_PY="$(head -n1 "$ROOT/backend/niimbotble" | sed 's/^#![[:space:]]*//')"
BACKEND_PY=""
FOUND_PY=""
for py in "$SHEBANG_PY" /usr/bin/python3; do
  [[ -x "$py" ]] || continue
  "$py" -I -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1 || continue
  FOUND_PY="${FOUND_PY:-$py}"
  if "$py" -I -c 'import bleak' >/dev/null 2>&1; then BACKEND_PY="$py"; break; fi
done
if [[ -z "$FOUND_PY" ]]; then
  echo "ERRO: Python 3.8 ou mais novo não encontrado ($SHEBANG_PY ou /usr/bin/python3)." >&2
  exit 1
fi
if [[ -z "$BACKEND_PY" ]]; then
  echo "ERRO: o pacote Python 'bleak' não está instalado no sistema para $FOUND_PY." >&2
  echo "O CUPS roda o backend sem os pacotes do usuário (pip --user não serve)." >&2
  echo "Instale o pacote da distribuição:" >&2
  echo "  Arch/CachyOS: sudo pacman -S python-bleak" >&2
  echo "  Debian/Ubuntu: sudo apt install python3-bleak" >&2
  echo "  Fedora: sudo dnf install python3-bleak" >&2
  exit 1
fi
if command -v systemctl >/dev/null 2>&1 && ! systemctl is-active --quiet bluetooth 2>/dev/null; then
  echo "AVISO: o bluetooth.service não está ativo. Ative com:" >&2
  echo "  sudo systemctl enable --now bluetooth" >&2
fi

# PDF-first filter uses the same system Python as the backend, and Ghostscript.
if ! command -v gs >/dev/null 2>&1 || ! "$BACKEND_PY" -I -c 'from PIL import Image' >/dev/null 2>&1; then
  echo "ERRO: instale Ghostscript e Pillow para a nova pipeline PDF." >&2
  echo "  Arch/CachyOS: sudo pacman -S --needed cups-filters ghostscript python-pillow" >&2
  echo "  Debian/Ubuntu: sudo apt install cups-filters ghostscript python3-pil" >&2
  echo "  Fedora: sudo dnf install cups-filters ghostscript python3-pillow" >&2
  exit 1
fi

# Build in a temporary directory: nothing is written into the package folder.
BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT
# shellcheck disable=SC2046  # cups-config output must be word-split into flags
cc -O2 -Wall -Wextra -o "$BUILD/niimbotb1-raster" \
  "$ROOT/filter/niimbotb1-raster.c" $(cups-config --cflags --libs)

sed "1s|^#!.*|#!$BACKEND_PY|" "$ROOT/backend/niimbotble" >"$BUILD/niimbotble"
$SUDO install -Dm755 -o root -g root "$BUILD/niimbotble" "$BACKEND_DIR/niimbotble"
$SUDO install -Dm755 -o root -g root "$BUILD/niimbotb1-raster" "$FILTER_DIR/niimbotb1-raster"
sed "1s|^#!.*|#!$BACKEND_PY|" "$ROOT/filter/niimbotb1-pdf" >"$BUILD/niimbotb1-pdf"
$SUDO install -Dm755 -o root -g root "$BUILD/niimbotb1-pdf" "$FILTER_DIR/niimbotb1-pdf"
$SUDO install -Dm644 -o root -g root "$ROOT/ppd/$PPD_NAME" "$PPD_DIR/$PPD_NAME"
for old in "${OLD_PPD_NAMES[@]}"; do
  [[ -f "$PPD_DIR/$old" ]] && $SUDO rm -f "$PPD_DIR/$old" && echo "Removido PPD antigo: $PPD_DIR/$old"
done
$SUDO install -Dm755 -o root -g root "$SCRIPTS/profile.sh" "$PROFILE_TOOL"
$SUDO install -dm755 -o root -g root "$CONF_DIR"
if [[ ! -f "$CONF_DIR/profiles.conf" ]]; then
  $SUDO install -m644 -o root -g root "$ROOT/config/profiles.conf" "$CONF_DIR/profiles.conf"
elif [[ "$(sha256sum "$CONF_DIR/profiles.conf" | cut -d' ' -f1)" == "0b97bf4b4bb27e2d7bf0d9575e764a91e834d0c074946cb4a0ffeaf396346bcd" ]]; then
  $SUDO install -m644 -o root -g root "$ROOT/config/profiles.conf" "$CONF_DIR/profiles.conf"
  echo "Perfis de fábrica atualizados (Gap 100%, Continuous 50%)."
elif ! cmp -s "$ROOT/config/profiles.conf" "$CONF_DIR/profiles.conf"; then
  # Keep the user's edited profiles; ship the new ones next to them.
  $SUDO install -m644 -o root -g root "$ROOT/config/profiles.conf" "$CONF_DIR/profiles.conf.new"
  echo "NOTA: $CONF_DIR/profiles.conf foi mantido (editado por você); a versão nova está em profiles.conf.new"
fi

# Restart CUPS with whatever init system is in use. A failed restart (no
# systemd running, e.g. a container or WSL) must not abort the installation
# halfway: CUPS runs the new backend and filter on the next job anyway.
if { command -v systemctl >/dev/null 2>&1 && $SUDO systemctl restart cups >/dev/null 2>&1; } \
   || { command -v rc-service >/dev/null 2>&1 && $SUDO rc-service cupsd restart >/dev/null 2>&1; } \
   || { command -v service >/dev/null 2>&1 && $SUDO service cups restart >/dev/null 2>&1; }; then
  :
else
  echo "NOTA: não foi possível reiniciar o CUPS automaticamente; reinicie-o se a versão nova não for usada."
fi
for _ in $(seq 1 20); do
  LC_ALL=C lpstat -r 2>/dev/null | grep -q 'is running' && break
  sleep 0.5
done
if ! LC_ALL=C lpstat -r 2>/dev/null | grep -q 'is running'; then
  echo "AVISO: o CUPS não está rodando; inicie-o para adicionar ou atualizar filas." >&2
fi

echo
echo "Driver NIIMBOT B1 Bluetooth LE $VERSION instalado (backend, filtro, PPD, perfis; Python: $BACKEND_PY)."

# Bring existing BLE queues up to date: new PPD and an error policy that never
# pauses the queue. Replacing a queue's PPD resets its default options, so the
# defaults chosen for the queue are read first and applied again afterwards
# (options that no longer exist, like EndFeed or Resolution, are dropped).
ppd_defaults() {  # "Option=Choice" for every PPD option of a queue
  LC_ALL=C $SUDO lpoptions -p "$1" -l 2>/dev/null | sed -n 's/^\([^/:]*\)[^:]*: .*\*\([^ ]*\).*$/\1=\2/p'
}
ppd_has_choice() {  # queue option choice
  LC_ALL=C $SUDO lpoptions -p "$1" -l 2>/dev/null | grep "^$2/" | tr ' ' '\n' | sed 's/^\*//' | grep -qxF -e "$3"
}
# Defaults that changed in 1.0.0. A queue still on the factory value of the
# 0.2.x versions moves to the new default (the value 1.0.0 is made for); any
# other value was chosen for the queue and is kept. Reported per queue.
declare -A OLD_FACTORY=([LengthScale]=100 [StartFeed]=0)
new_default() {  # option -> default choice of the new PPD
  sed -n "s/^\*Default$1: *\([^ ]*\).*$/\1/p" "$PPD_DIR/$PPD_NAME" | head -n1
}
QUEUES="$(LC_ALL=C lpstat -v 2>/dev/null | sed -n 's/^device for \([^:]*\): niimbotble:.*$/\1/p' || true)"
if [[ -n "$QUEUES" ]]; then
  echo
  while read -r q; do
    OLD_DEFAULTS="$(ppd_defaults "$q")"
    # Gap 50% was the old factory default. Migrate it only on an older queue.
    if $SUDO grep -Eq '^\*FileVersion: "(0\.|1\.[012]\.)' "/etc/cups/ppd/$q.ppd" 2>/dev/null \
       && grep -qx 'LabelType=Gap' <<<"$OLD_DEFAULTS"; then
      OLD_DEFAULTS="$(sed 's/^LengthScale=50$/LengthScale=100/' <<<"$OLD_DEFAULTS")"
    fi
    # Only migrate the factory defaults of pre-1.0 queues. Keep deliberate
    # 100% / 0 mm calibration on queues already running 1.x.
    LEGACY_QUEUE=0
    if $SUDO grep -Eq '^\*FileVersion: "0\.' "/etc/cups/ppd/$q.ppd" 2>/dev/null; then
      LEGACY_QUEUE=1
    fi
    $SUDO lpadmin -p "$q" -P "$PPD_DIR/$PPD_NAME" -o printer-error-policy=retry-job 2>&1 \
      | grep -v -i 'deprecated' || true
    kept=()
    adopted=()
    while IFS='=' read -r opt choice; do
      [[ -n "$opt" ]] || continue
      if [[ "$LEGACY_QUEUE" -eq 1 && -n "${OLD_FACTORY[$opt]:-}" && "${OLD_FACTORY[$opt]}" == "$choice" ]]; then
        new="$(new_default "$opt")"
        if [[ -n "$new" && "$new" != "$choice" ]] && ppd_has_choice "$q" "$opt" "$new"; then
          $SUDO lpadmin -p "$q" -o "$opt=$new" >/dev/null 2>&1 && adopted+=("$opt: $choice -> $new")
          continue
        fi
      fi
      if ppd_has_choice "$q" "$opt" "$choice"; then
        $SUDO lpadmin -p "$q" -o "$opt=$choice" >/dev/null 2>&1 && kept+=("$opt=$choice")
      fi
    done <<<"$OLD_DEFAULTS"
    echo "Fila '$q' atualizada para o PPD $VERSION (configurações mantidas: ${kept[*]:-nenhuma})."
    if (( ${#adopted[@]} )); then
      echo "  Padrões antigos de fábrica trocados pelos novos padrões $VERSION:"
      for a in "${adopted[@]}"; do echo "    $a"; done
      echo "  Para voltar a um valor antigo: sudo lpadmin -p $q -o Opção=valor"
    fi
  done <<<"$QUEUES"
fi

if [[ "$ADD_PRINTER" -eq 1 ]]; then
  echo
  if ! "$SCRIPTS/auto-add-printer.sh"; then
    echo
    echo "A impressora não foi adicionada agora. Ligue-a e rode depois:"
    echo "  $SCRIPTS/auto-add-printer.sh"
  fi
else
  echo "Para adicionar a impressora: $SCRIPTS/auto-add-printer.sh"
fi
echo
echo "Perfis de mídia: niimbot-b1-ble-profile standard   (etiquetas 50 x 30 mm, padrão)"
echo "                 niimbot-b1-ble-profile continuous (papel contínuo 50 x 150 mm)"
