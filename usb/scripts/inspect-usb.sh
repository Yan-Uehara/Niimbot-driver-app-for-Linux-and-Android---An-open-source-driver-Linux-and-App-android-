#!/usr/bin/env bash
set -uo pipefail

# Diagnóstico da conexão USB da NIIMBOT B1 (só leitura; não imprime nada).
#   scripts/inspect-usb.sh           interfaces USB, endpoints, drivers do kernel, porta
#                                    serial, permissões, regra udev, ModemManager, filas
#   scripts/inspect-usb.sh --probe   também conversa com a impressora: handshake e
#                                    leitura de modelo/bateria/firmware (sem imprimir)
# Cole a saída ao pedir ajuda.

PROBE=0
[[ "${1:-}" == "--probe" ]] && PROBE=1
[[ "${1:-}" == "-h" || "${1:-}" == "--help" ]] && { sed -n '4,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0; }

VID=3513 PID=0002
section() { printf '\n== %s\n' "$1"; }

section "Dispositivos USB $VID:$PID"
if command -v lsusb >/dev/null 2>&1; then
    lsusb -d "$VID:$PID" || echo "(nenhum: impressora desligada, desconectada ou cabo só de carga)"
else
    echo "(lsusb não instalado: Arch: sudo pacman -S usbutils)"
fi

found=0
for dev in /sys/bus/usb/devices/*; do
    [[ -f "$dev/idVendor" ]] || continue
    [[ "$(cat "$dev/idVendor")" == "$VID" && "$(cat "$dev/idProduct")" == "$PID" ]] || continue
    found=1
    section "Dispositivo $(basename "$dev")"
    for a in manufacturer product serial speed version bNumInterfaces bConfigurationValue; do
        [[ -f "$dev/$a" ]] && printf '  %-20s %s\n' "$a" "$(cat "$dev/$a")"
    done
    for intf in "$dev"/"$(basename "$dev")":*; do
        [[ -d "$intf" ]] || continue
        drv="$(basename "$(readlink -f "$intf/driver" 2>/dev/null)" 2>/dev/null)"
        printf '  interface %-10s classe %s/%s/%s  driver: %s\n' "${intf##*:}" \
            "$(cat "$intf/bInterfaceClass")" "$(cat "$intf/bInterfaceSubClass")" \
            "$(cat "$intf/bInterfaceProtocol")" "${drv:-(nenhum)}"
        for ep in "$intf"/ep_*; do
            [[ -d "$ep" ]] || continue
            printf '      endpoint %s  %-10s %-4s maxpacket %s\n' "$(cat "$ep/bEndpointAddress")" \
                "$(cat "$ep/type")" "$(cat "$ep/direction" 2>/dev/null)" "$(( 16#$(cat "$ep/wMaxPacketSize") ))"
        done
        for t in "$intf"/tty/*; do
            [[ -e "$t" ]] && printf '      porta serial: /dev/%s  %s\n' "$(basename "$t")" "$(ls -l "/dev/$(basename "$t")" 2>/dev/null | awk '{print $1, $3, $4}')"
        done
    done
done
(( found )) || echo "Nenhuma NIIMBOT B1 na USB."
echo
echo "Classes: 02/0a = CDC-ACM (serial: é a interface que este driver usa), 07 = impressora"
echo "(usblp), 03 = HID. O driver USB conversa com a B1 pela porta serial /dev/ttyACMn."

section "Driver USB instalado"
for f in /usr/lib/cups/backend/niimbotusb /usr/lib/cups/filter/niimbotb1usb-raster \
         /usr/share/ppd/Niimbot-B1-USB.ppd /etc/udev/rules.d/60-niimbot-b1-usb.rules; do
    if [[ -e "$f" ]]; then printf '  ok       %s\n' "$f"; else printf '  FALTANDO %s\n' "$f"; fi
done
[[ -f /etc/udev/rules.d/60-niimbot-b1-usb.rules ]] && \
    echo "  grupo da regra udev: $(grep -o 'GROUP="[^"]*"' /etc/udev/rules.d/60-niimbot-b1-usb.rules)"
[[ -d /var/spool/cups/tmp ]] && echo "  grupo do CUPS: $(stat -c %G /var/spool/cups/tmp 2>/dev/null)"

section "Possíveis conflitos"
if command -v systemctl >/dev/null 2>&1 && systemctl is-active --quiet ModemManager 2>/dev/null; then
    echo "  ModemManager ativo: a regra udev o manda ignorar a B1 (ID_MM_DEVICE_IGNORE)."
else
    echo "  ModemManager não está ativo."
fi
if grep -qw usblp /proc/modules 2>/dev/null; then
    echo "  usblp carregado: ele só pega interfaces de classe impressora (07); a porta serial"
    echo "  usada por este driver não é afetada. Não é preciso desativá-lo."
else
    echo "  usblp não carregado."
fi
if command -v lsof >/dev/null 2>&1; then
    for t in /dev/ttyACM*; do
        [[ -e "$t" ]] && lsof "$t" 2>/dev/null | sed -n '2,$p' | sed "s|^|  em uso: |"
    done
fi

section "Filas CUPS do driver USB"
LC_ALL=C lpstat -v 2>/dev/null | grep niimbotusb: || echo "  (nenhuma: scripts/add-printer.sh)"

section "Descoberta pelo backend"
if [[ -x /usr/lib/cups/backend/niimbotusb ]]; then
    /usr/lib/cups/backend/niimbotusb 2>/dev/null || true
fi

if (( PROBE )); then
    section "Teste de comunicação (handshake, sem imprimir)"
    if [[ -x /usr/lib/cups/backend/niimbotusb ]]; then
        /usr/lib/cups/backend/niimbotusb --probe 2>&1 | grep -v '^DEBUG'
    else
        echo "  Instale o driver primeiro."
    fi
fi
