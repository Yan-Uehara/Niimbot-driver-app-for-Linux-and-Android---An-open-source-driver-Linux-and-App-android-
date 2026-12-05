#!/usr/bin/env bash
set -euo pipefail

# Instalador / atualizador do driver CUPS NIIMBOT B1 USB.
#   scripts/install.sh                     compila e instala, instala a regra udev,
#                                          atualiza as filas USB existentes e adiciona a
#                                          impressora se ela estiver conectada
#   scripts/install.sh --no-add-printer    sem procurar/adicionar a impressora
# Só mexe em arquivos deste driver (niimbotusb, niimbotb1usb-raster,
# Niimbot-B1-USB.ppd, 60-niimbot-b1-usb.rules, /etc/niimbot-b1-usb,
# niimbot-b1-usb-profile): o driver Bluetooth LE, se instalado, não é tocado.
# Backend USB usa biblioteca padrão; o filtro PDF usa Pillow.

VERSION="1.3.0"
SCRIPTS="$(cd -- "$(dirname -- "$0")" && pwd)"
ROOT="$(cd -- "$SCRIPTS/.." && pwd)"
BACKEND_DIR="/usr/lib/cups/backend"
FILTER_DIR="/usr/lib/cups/filter"
PPD_DIR="/usr/share/ppd"
PPD_NAME="Niimbot-B1-USB.ppd"
UDEV_RULE="/etc/udev/rules.d/60-niimbot-b1-usb.rules"
CONF_DIR="/etc/niimbot-b1-usb"
PROFILE_TOOL="/usr/local/bin/niimbot-b1-usb-profile"

ADD_PRINTER=1
for arg in "$@"; do
  case "$arg" in
    --no-add-printer) ADD_PRINTER=0 ;;
    -h|--help) sed -n '4,12p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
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
SHEBANG_PY="$(head -n1 "$ROOT/backend/niimbotusb" | sed 's/^#![[:space:]]*//')"
BACKEND_PY=""
for py in "$SHEBANG_PY" /usr/bin/python3; do
  [[ -x "$py" ]] || continue
  if "$py" -I -c 'import sys, termios, fcntl; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1; then
    BACKEND_PY="$py"; break
  fi
done
if [[ -z "$BACKEND_PY" ]]; then
  echo "ERRO: Python 3.8 ou mais novo não encontrado ($SHEBANG_PY ou /usr/bin/python3)." >&2
  exit 1
fi
if ! modinfo cdc_acm >/dev/null 2>&1 && ! grep -qw cdc_acm /proc/modules 2>/dev/null \
   && [[ ! -d /sys/bus/usb/drivers/cdc_acm ]]; then
  echo "AVISO: o módulo do kernel cdc_acm (porta serial USB) não foi encontrado. Ele vem" >&2
  echo "nos kernels das distribuições comuns; sem ele a B1 não aparece como /dev/ttyACM*." >&2
fi

# Group CUPS runs backends with: the group of its TempDir (root:GROUP 1770),
# else the Group of cups-files.conf, else "lp".
CUPS_GROUP=""
[[ -d /var/spool/cups/tmp ]] && CUPS_GROUP="$(stat -c %G /var/spool/cups/tmp 2>/dev/null || true)"
if [[ -z "$CUPS_GROUP" || "$CUPS_GROUP" == root ]]; then
  CUPS_GROUP="$(sed -n 's/^[[:space:]]*Group[[:space:]]\+\([^[:space:]]\+\).*/\1/p' /etc/cups/cups-files.conf 2>/dev/null | tail -n1)"
fi
if [[ -z "$CUPS_GROUP" ]] || ! getent group "$CUPS_GROUP" >/dev/null 2>&1; then
  CUPS_GROUP="lp"
fi

# PDF-first filter uses the same system Python as the backend, and Ghostscript.
if ! command -v gs >/dev/null 2>&1 || ! "$BACKEND_PY" -I -c 'from PIL import Image' >/dev/null 2>&1; then
  echo "ERRO: instale Ghostscript e Pillow para a nova pipeline PDF." >&2
  echo "  Arch/CachyOS: sudo pacman -S --needed cups-filters ghostscript python-pillow" >&2
  echo "  Debian/Ubuntu: sudo apt install cups-filters ghostscript python3-pil" >&2
  echo "  Fedora: sudo dnf install cups-filters ghostscript python3-pillow" >&2
  exit 1
fi

BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT
# shellcheck disable=SC2046  # cups-config output must be word-split into flags
cc -O2 -Wall -Wextra -o "$BUILD/niimbotb1usb-raster" \
  "$ROOT/filter/niimbotb1usb-raster.c" $(cups-config --cflags --libs)
sed "1s|^#!.*|#!$BACKEND_PY|" "$ROOT/backend/niimbotusb" >"$BUILD/niimbotusb"
sed "s/@CUPS_GROUP@/$CUPS_GROUP/" "$ROOT/udev/60-niimbot-b1-usb.rules" >"$BUILD/60-niimbot-b1-usb.rules"

$SUDO install -Dm755 -o root -g root "$BUILD/niimbotusb" "$BACKEND_DIR/niimbotusb"
$SUDO install -Dm755 -o root -g root "$BUILD/niimbotb1usb-raster" "$FILTER_DIR/niimbotb1usb-raster"
sed "1s|^#!.*|#!$BACKEND_PY|" "$ROOT/filter/niimbotb1usb-pdf" >"$BUILD/niimbotb1usb-pdf"
$SUDO install -Dm755 -o root -g root "$BUILD/niimbotb1usb-pdf" "$FILTER_DIR/niimbotb1usb-pdf"
$SUDO install -Dm644 -o root -g root "$ROOT/ppd/$PPD_NAME" "$PPD_DIR/$PPD_NAME"
$SUDO install -Dm644 -o root -g root "$BUILD/60-niimbot-b1-usb.rules" "$UDEV_RULE"
$SUDO install -Dm755 -o root -g root "$SCRIPTS/profile.sh" "$PROFILE_TOOL"
$SUDO install -dm755 -o root -g root "$CONF_DIR"
if [[ ! -f "$CONF_DIR/profiles.conf" ]]; then
  $SUDO install -m644 -o root -g root "$ROOT/config/profiles.conf" "$CONF_DIR/profiles.conf"
elif [[ "$(sha256sum "$CONF_DIR/profiles.conf" | cut -d' ' -f1)" == "e9d55feba5d8f2ed3df9355cd48426576bdd2d481ae495ab3b9d66bf34816997" ]]; then
  $SUDO install -m644 -o root -g root "$ROOT/config/profiles.conf" "$CONF_DIR/profiles.conf"
  echo "Perfis de fábrica atualizados (Gap 100%, Continuous 50%)."
elif ! cmp -s "$ROOT/config/profiles.conf" "$CONF_DIR/profiles.conf"; then
  $SUDO install -m644 -o root -g root "$ROOT/config/profiles.conf" "$CONF_DIR/profiles.conf.new"
  echo "NOTA: $CONF_DIR/profiles.conf foi mantido (editado por você); a versão nova está em profiles.conf.new"
fi

# Apply the udev rule to a B1 that is already plugged in.
if command -v udevadm >/dev/null 2>&1; then
  $SUDO udevadm control --reload-rules >/dev/null 2>&1 || true
  $SUDO udevadm trigger --action=change --subsystem-match=tty >/dev/null 2>&1 || true
  $SUDO udevadm settle --timeout=5 >/dev/null 2>&1 || true
else
  echo "NOTA: udevadm não encontrado; desconecte e reconecte a impressora para aplicar a regra udev."
fi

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
echo "Driver NIIMBOT B1 USB $VERSION instalado (backend, filtro, PPD, regra udev para o grupo"
echo "'$CUPS_GROUP', perfis; Python: $BACKEND_PY)."

ppd_defaults() {  # "Option=Choice" for every PPD option of a queue
  LC_ALL=C $SUDO lpoptions -p "$1" -l 2>/dev/null | sed -n 's/^\([^/:]*\)[^:]*: .*\*\([^ ]*\).*$/\1=\2/p'
}
ppd_has_choice() {  # queue option choice
  LC_ALL=C $SUDO lpoptions -p "$1" -l 2>/dev/null | grep "^$2/" | tr ' ' '\n' | sed 's/^\*//' | grep -qxF -e "$3"
}
QUEUES="$(LC_ALL=C lpstat -v 2>/dev/null | sed -n 's/^device for \([^:]*\): niimbotusb:.*$/\1/p' || true)"
if [[ -n "$QUEUES" ]]; then
  echo
  while read -r q; do
    OLD_DEFAULTS="$(ppd_defaults "$q")"
    # Gap 50% was the old factory default. Migrate it only on an older queue.
    if $SUDO grep -Eq '^\*FileVersion: "(0\.|1\.[012]\.)' "/etc/cups/ppd/$q.ppd" 2>/dev/null \
       && grep -qx 'LabelType=Gap' <<<"$OLD_DEFAULTS"; then
      OLD_DEFAULTS="$(sed 's/^LengthScale=50$/LengthScale=100/' <<<"$OLD_DEFAULTS")"
    fi
    $SUDO lpadmin -p "$q" -P "$PPD_DIR/$PPD_NAME" -o printer-error-policy=retry-job 2>&1 \
      | grep -v -i 'deprecated' || true
    kept=()
    while IFS='=' read -r opt choice; do
      [[ -n "$opt" ]] || continue
      if ppd_has_choice "$q" "$opt" "$choice"; then
        $SUDO lpadmin -p "$q" -o "$opt=$choice" >/dev/null 2>&1 && kept+=("$opt=$choice")
      fi
    done <<<"$OLD_DEFAULTS"
    echo "Fila '$q' atualizada para o PPD $VERSION (configurações mantidas: ${kept[*]:-nenhuma})."
  done <<<"$QUEUES"
fi

if [[ "$ADD_PRINTER" -eq 1 && -z "$QUEUES" ]]; then
  echo
  "$SCRIPTS/add-printer.sh" --auto || true
elif [[ -z "$QUEUES" ]]; then
  echo "Para adicionar a impressora: $SCRIPTS/add-printer.sh"
fi
echo
echo "Perfis de mídia: niimbot-b1-usb-profile standard   (etiquetas 50 x 30 mm, padrão)"
echo "                 niimbot-b1-usb-profile continuous (papel contínuo 50 x 150 mm)"
echo "Diagnóstico da conexão USB: $SCRIPTS/inspect-usb.sh"
