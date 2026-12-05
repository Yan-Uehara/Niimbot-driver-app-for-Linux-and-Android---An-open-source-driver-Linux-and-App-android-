# Instalação, atualização e remoção

Os dois drivers são independentes: instale só o que for usar. Cada pasta tem
os seus próprios scripts; rode-os de dentro do pacote extraído, como usuário
comum (eles chamam o `sudo` quando precisam).

## Requisitos

| | Bluetooth LE | USB |
|---|---|---|
| CUPS (com cups-filters e Ghostscript) | sim | sim |
| Compilador C e cabeçalhos do CUPS (`cc`, `cups-config`) | sim | sim |
| Python 3.8 ou mais novo, no sistema | sim | sim |
| Bleak (Python), instalado no sistema | sim | não |
| BlueZ (`bluetooth.service` rodando) | sim | não |
| Módulo do kernel `cdc_acm` | não | sim (vem em quase todos os kernels) |
| udev | não | sim |

O CUPS roda o backend com o Python do sistema: um Bleak instalado com
`pip --user` ou num ambiente virtual não é visto. Se a sua distribuição não
tiver o pacote do Bleak, instale-o para o Python do sistema (por exemplo
`sudo python3 -m pip install bleak`, onde a distribuição permitir).

### Arch Linux / CachyOS / Manjaro / EndeavourOS

```bash
sudo pacman -S --needed cups cups-filters ghostscript python-pillow gcc python
sudo pacman -S --needed bluez bluez-utils python-bleak     # só para o Bluetooth LE
sudo systemctl enable --now cups
sudo systemctl enable --now bluetooth                      # só para o Bluetooth LE
```

No Arch, os cabeçalhos do CUPS já vêm no pacote `cups`. O grupo do CUPS
costuma ser `cups` (o instalador USB descobre sozinho).

### Debian / Ubuntu / Linux Mint

```bash
sudo apt install cups cups-filters ghostscript gcc libcups2-dev python3 python3-pil
sudo apt install bluez python3-bleak                      # só para o Bluetooth LE
```

Nessas distribuições o Python costuma ser só `/usr/bin/python3`; o instalador
percebe e grava esse caminho no backend. O grupo do CUPS costuma ser `lp`.
Se o seu CUPS for o pacote snap (`snap list cups` mostra), use o CUPS do
`apt`: o snap não aceita backends de terceiros em `/usr/lib/cups`.

### Fedora

```bash
sudo dnf install cups cups-filters ghostscript gcc cups-devel python3 python3-pillow
sudo dnf install bluez python3-bleak                      # só para o Bluetooth LE
```

Com SELinux em modo *enforcing*, se o CUPS não conseguir abrir a porta USB ou
o Bluetooth, veja `sudo ausearch -m avc -ts recent`. Os testes deste pacote
não foram feitos com SELinux.

### openSUSE

```bash
sudo zypper install cups cups-filters ghostscript gcc cups-devel python3 python3-pillow
sudo zypper install bluez python3-bleak                   # só para o Bluetooth LE
```

### Sem systemd (Artix, Void, Alpine, contêineres, WSL)

Os scripts reiniciam o CUPS com `systemctl`, `rc-service` ou `service`, o que
existir. Se nenhum funcionar, eles avisam e seguem; reinicie o CUPS à mão.

## Bluetooth LE

```bash
bluetooth-ble/scripts/install.sh            # instala ou atualiza e adiciona a impressora
bluetooth-ble/scripts/install.sh --no-add-printer
```

1. Compila o filtro numa pasta temporária.
2. Instala `niimbotble` (backend), `niimbotb1-pdf` (filtro principal), `niimbotb1-raster` (fallback),
   `Niimbot-B1-BLE.ppd`, `niimbot-b1-ble-profile` e
   `/etc/niimbot-b1-ble/profiles.conf`.
3. Reinicia o CUPS.
4. Atualiza as filas BLE que já existem (mantém as configurações delas).
5. Procura a impressora (acorde a B1 antes) e cria a fila `Niimbot_B1`, ou
   retoma uma fila pausada.

Outros scripts:

| Script | Para quê |
|---|---|
| `auto-add-printer.sh [--queue NOME] [--tries N]` | cria a fila ou retoma uma fila pausada, sem perguntas |
| `rescan-and-add-printer.sh [--queue NOME]` | procura de novo e deixa você escolher a impressora |
| `calibrate.sh [--queue NOME]` | mede a correção de comprimento e o topo da etiqueta |
| `fresh-install.sh [--yes] [--no-add-printer]` | remove tudo do BLE (inclusive perfis) e instala de novo |
| `uninstall.sh [--keep-queues | --purge] [--yes]` | remove o driver BLE |

Fila manual, se preferir (MAC com **hífens**, o CUPS não aceita dois-pontos):

```bash
sudo lpadmin -p Niimbot_B1 -E -v niimbotble://08-06-04-5A-C0-23 \
  -P /usr/share/ppd/Niimbot-B1-BLE.ppd -o printer-error-policy=retry-job
```

## USB

Ligue a B1 no cabo (um cabo de dados, não só de carga) e:

```bash
usb/scripts/install.sh                      # instala ou atualiza e adiciona a impressora
usb/scripts/install.sh --no-add-printer
```

1. Confere o compilador, o CUPS, o Python e o módulo `cdc_acm`.
2. Descobre o grupo do CUPS (dono de `/var/spool/cups/tmp`, ou `Group` em
   `/etc/cups/cups-files.conf`, ou `lp`).
3. Instala `niimbotusb` (backend), `niimbotb1usb-pdf` (filtro principal), `niimbotb1usb-raster` (fallback),
   `Niimbot-B1-USB.ppd`, a regra `/etc/udev/rules.d/60-niimbot-b1-usb.rules`
   (com o grupo descoberto), `niimbot-b1-usb-profile` e
   `/etc/niimbot-b1-usb/profiles.conf`.
4. Recarrega o udev e reaplica a regra à impressora conectada.
5. Reinicia o CUPS e atualiza as filas USB existentes.
6. Se ainda não houver fila USB, procura a B1 e cria `Niimbot_B1_USB`.

Outros scripts:

| Script | Para quê |
|---|---|
| `add-printer.sh [--auto] [--any] [--queue NOME]` | cria a fila (pergunta qual B1 se houver mais de uma) |
| `inspect-usb.sh [--probe]` | diagnóstico só de leitura; `--probe` conversa com a impressora sem imprimir |
| `calibrate.sh [--queue NOME]` | igual à do Bluetooth |
| `uninstall.sh [--keep-queues | --purge] [--yes]` | remove o driver USB |

O endereço da fila usa o número de série da B1 (`niimbotusb://B1?serial=…`),
então ela continua achando a impressora se você trocar de porta USB. Uma B1
sem número de série usa a porta (`?port=1-2`).

Fila manual:

```bash
/usr/lib/cups/backend/niimbotusb            # mostra o endereço da B1 conectada
sudo lpadmin -p Niimbot_B1_USB -E -v 'niimbotusb://B1?serial=SEU_SERIAL' \
  -P /usr/share/ppd/Niimbot-B1-USB.ppd -o printer-error-policy=retry-job
```

## Atualizar

Rode o `install.sh` da versão nova. As filas existentes recebem o PPD novo e
mantêm as configurações; o instalador mostra o que manteve. Na passagem da
0.2.x para a 1.0.0, valores que ainda eram o padrão de fábrica antigo
(`LengthScale=100`, `StartFeed=0`) viram os padrões novos (100 % Gap e 5 mm para contínuo), e o
instalador avisa. O seu `profiles.conf` editado é mantido.

## Remover

```bash
bluetooth-ble/scripts/uninstall.sh          # só o Bluetooth LE
usb/scripts/uninstall.sh                    # só o USB
```

Cada um lista o que vai remover e pergunta antes (`--yes` para não
perguntar). Por padrão remove as filas do próprio driver, o backend, o filtro,
o PPD, o comando de perfis e (USB) a regra udev, mas **mantém** a pasta de
perfis em `/etc`. `--purge` apaga também essa pasta. `--keep-queues` mantém as
filas (voltam a funcionar quando você reinstalar). Pacotes do sistema (cups,
bluez, python-bleak) nunca são removidos, e o outro driver nunca é tocado.

## Arquivos instalados

| | Bluetooth LE | USB |
|---|---|---|
| Backend | `/usr/lib/cups/backend/niimbotble` | `/usr/lib/cups/backend/niimbotusb` |
| Filtro | `/usr/lib/cups/filter/niimbotb1-raster` | `/usr/lib/cups/filter/niimbotb1usb-raster` |
| PPD | `/usr/share/ppd/Niimbot-B1-BLE.ppd` | `/usr/share/ppd/Niimbot-B1-USB.ppd` |
| Perfis | `/etc/niimbot-b1-ble/profiles.conf` | `/etc/niimbot-b1-usb/profiles.conf` |
| Comando de perfis | `/usr/local/bin/niimbot-b1-ble-profile` | `/usr/local/bin/niimbot-b1-usb-profile` |
| udev | — | `/etc/udev/rules.d/60-niimbot-b1-usb.rules` |
| Progresso de trabalhos | `niimbotble-job*` na pasta temporária do CUPS | `niimbotusb-job*` |

Algumas distribuições usam `/usr/libexec/cups` em vez de `/usr/lib/cups`; o
desinstalador procura nos dois.
</content>
</invoke>

This standalone branch contains only `bluetooth-ble/`; references to the other transport in the shared guide describe its separate branch.
