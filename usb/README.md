# NIIMBOT B1 — driver CUPS USB (`niimbotusb` 1.3.0)

Imprime na NIIMBOT B1 pelo cabo USB, pelo CUPS. É um driver próprio: não usa
nada do Bluetooth (nem BlueZ, nem Bleak) e pode ser instalado, atualizado e
removido sem tocar no driver Bluetooth LE.

> **Situação:** testado com um CUPS real e com uma B1 simulada, **ainda não
> numa B1 física**. Antes de confiar nele, faça a
> [validação física](#validação-física-pendente).

## Identificação

| | |
|---|---|
| Impressora | USB `3513:0002` (NIIMBOT B1) |
| Backend | `niimbotusb` → `/usr/lib/cups/backend/niimbotusb` |
| Endereço da fila | `niimbotusb://B1?serial=…` (ou `?port=…`, `?device=/dev/ttyACMn`, ou `niimbotusb://B1`) |
| Filtros | `niimbotb1usb-pdf`, `niimbotb1usb-raster` (fallback) → `/usr/lib/cups/filter/` |
| PPD | `Niimbot-B1-USB.ppd` (`NIMB1USB.PPD`) → `/usr/share/ppd/` |
| Modelo no CUPS | "NIIMBOT B1 USB (niimbotusb) 1.3.0" |
| Fila criada | `Niimbot_B1_USB` |
| Regra udev | `/etc/udev/rules.d/60-niimbot-b1-usb.rules` |
| Perfis | `/etc/niimbot-b1-usb/profiles.conf`, comando `niimbot-b1-usb-profile` |
| Progresso de trabalhos | `niimbotusb-job*.json` na pasta temporária do CUPS |

## Instalar

```bash
sudo pacman -S --needed cups cups-filters ghostscript python-pillow gcc python
sudo systemctl enable --now cups
usb/scripts/install.sh            # com a B1 ligada no cabo
```

Outras distribuições, atualização e remoção:
[installation.md](../shared-documentation/installation.md).

## Usar

Igual ao Bluetooth, com a fila `Niimbot_B1_USB`:

```bash
lp -d Niimbot_B1_USB etiqueta.pdf
lp -d Niimbot_B1_USB -o PageSize=Custom.40x25mm -n 3 etiqueta.pdf
niimbot-b1-usb-profile continuous     # papel contínuo 50 x 150 mm
niimbot-b1-usb-profile standard       # etiquetas 50 x 30 mm (padrão)
```

Opções e padrões iguais aos do driver Bluetooth (203 dpi fixo, `LengthScale`
100 % Gap / 50 % Continuous, `LengthMode` Keep, `StartFeed` 5 mm, tipos de papel, densidade,
velocidade, `ContinuousLength`), menos `BleTransfer`. Detalhes em
[media-profiles.md](../shared-documentation/media-profiles.md).

## Scripts

| Script | |
|---|---|
| `scripts/install.sh [--no-add-printer]` | compila, instala ou atualiza, regra udev, filas, adiciona a impressora |
| `scripts/add-printer.sh [--auto] [--any] [--queue NOME]` | cria ou atualiza a fila; `--any` cria sem a impressora conectada |
| `scripts/inspect-usb.sh [--probe]` | diagnóstico só de leitura; `--probe` conversa com a B1 sem imprimir |
| `scripts/calibrate.sh [--queue NOME]` | igual à do Bluetooth |
| `scripts/profile.sh` | o comando `niimbot-b1-usb-profile` |
| `scripts/uninstall.sh [--keep-queues \| --purge] [--yes]` | remove só o driver USB (pergunta antes) |

## Como o driver USB fala com a B1

**Transporte.** No Linux, a B1 aparece como uma porta serial USB (classe
CDC-ACM, módulo `cdc_acm`, dispositivo `/dev/ttyACMn`). Por essa porta ela
fala exatamente o mesmo protocolo NIIMBOT do Bluetooth: pacotes
`55 55 comando tamanho dados xor AA AA`.

Base para isso (nenhum comando foi inventado):

- a biblioteca de referência do protocolo NIIMBOT (niimbluelib, do projeto
  NiimBlue) tem um cliente serial que manda os mesmos pacotes a 115200 baud,
  com 10 ms entre pacotes, e é usado pelo niimblue-node no modo serial;
- ferramentas de firmware da B1 imprimem pela USB abrindo `/dev/ttyACM0` com
  pyserial e descrevem a B1 como "uma porta serial" ao ser conectada.

**Sequência de impressão** (a mesma da B1 no driver Bluetooth e na biblioteca
de referência): conexão (`0xC1`), modelo (`0x40`), densidade (`0x21`), tipo
de papel (`0x23`), início (`0x01`), página (`0x03`, `0x13`), linhas
(`0x84`/`0x85`, com a contagem de pontos por terço da cabeça), fim de página
(`0xE3`), estado (`0xA3`), fim (`0xF3`).

**Como a porta é usada.**

- Encontrada pelo sysfs: o backend procura em `/sys/class/tty/ttyACM*` a
  porta cujo dispositivo USB é `3513:0002` e lê o número de série e a porta
  física. Não depende do número da interface nem de `lsusb`/libusb.
- Aberta em modo bruto (8N1, 115200, sem eco, sem controle de linha) e em
  **exclusividade**: `flock` (dois trabalhos nunca escrevem juntos; o segundo
  espera) e `TIOCEXCL` (outros programas não abrem a porta no meio).
- Liberada no fim de **cada** tentativa (sucesso, erro, cancelamento ou cabo
  solto): `TIOCNXCL`, fecha a porta, solta o `flock`.
- Cabo solto: a leitura dá erro, o backend entende como conexão perdida,
  espera a porta voltar (a cada 2 s nos primeiros 2 minutos, depois a cada
  10 s) e retoma só as etiquetas que faltam. Se a impressora continuou
  imprimindo (bateria), espera ela terminar e não reimprime nada.
- Trabalhos repetidos: o progresso de cada trabalho fica salvo enquanto ele
  existe; uma nova tentativa do mesmo trabalho começa de onde parou.

**Permissões (udev).** O CUPS roda o backend com um usuário sem privilégios.
A regra `60-niimbot-b1-usb.rules` dá a porta da B1 ao grupo do CUPS (modo
0660), ao usuário logado (`uaccess`, para o `--probe`) e manda o ModemManager
ignorá-la (ele costuma testar portas CDC-ACM como se fossem modems). O grupo é
descoberto na instalação.

**`usblp`.** O módulo `usblp` só se liga a interfaces de classe impressora
(07). A B1 é usada pela interface serial, então não há conflito e nenhum
módulo do kernel é desativado. O `inspect-usb.sh` mostra qual driver está
ligado a cada interface.

### A interface "MI_02"

No Windows, `MI_02` no identificador de hardware significa "interface número
2 de um dispositivo composto". O driver não depende do número da interface:
ele usa a porta serial que o `cdc_acm` criar, seja qual for a interface. O
que **não** foi possível conferir sem a impressora é se a interface 2 da B1 é
a de dados do CDC-ACM (o esperado) ou outra coisa. O `inspect-usb.sh` lista
todas as interfaces, classes, endpoints e drivers.

Se a B1 não criar nenhuma porta `/dev/ttyACM*`, o driver USB não funciona com
ela, e seria preciso outro transporte (acesso direto aos endpoints). Isso não
foi implementado porque, sem ver os descritores da impressora, seria
adivinhação.

## Validação física pendente

Faça na ordem; se um passo falhar, pare e guarde a saída.

1. Conecte a B1 e rode `usb/scripts/inspect-usb.sh`. Esperado: o dispositivo
   `3513:0002`, uma interface de classe `0a` (ou `02`) com driver `cdc_acm`,
   uma porta `/dev/ttyACMn` com `crw-rw----` e o grupo do CUPS, e uma linha
   de descoberta `direct niimbotusb://B1?serial=…`.
2. `usb/scripts/inspect-usb.sh --probe`: deve mostrar modelo B1, bateria,
   firmware e hardware, sem imprimir.
3. Uma etiqueta 50 × 30 mm no perfil Standard; confira o tamanho com uma
   régua (com o perfil Gap a 100 %; confirme em papel real).
4. `lp -n 3`: três etiquetas, nenhuma a mais.
5. Perfil Continuous: margem de ~5 mm antes da primeira etiqueta, ~17 mm do
   firmware no fim.
6. Tamanho personalizado (`Custom.40x25mm`) e uma página de 80 × 48 mm
   (deve sair girada).
7. Tire o cabo no meio de um trabalho de 5 etiquetas e ponha de volta: o
   trabalho deve continuar sem repetir etiquetas.
8. Mande um trabalho com a impressora desligada e ligue depois: deve imprimir
   sozinho.
9. Cancele no botão da impressora: o trabalho deve sumir do CUPS.

## Limitações conhecidas

- Sem validação numa B1 física (veja acima). Em especial: se a B1 responde
  pela USB à mesma conexão inicial (`0xC1`) e ao mesmo tamanho de envio que
  pelo Bluetooth (o driver manda 8 linhas por escrita, com 10 ms entre
  comandos, como o cliente serial de referência).
- Só funciona se a B1 aparecer como porta serial CDC-ACM.
- `PrintSpeed`, como no Bluetooth, só é enviado quando escolhido; se o
  firmware não aceitar, o trabalho segue na velocidade da impressora.
- Se a B1 estiver conectada pelo Bluetooth e pelo cabo ao mesmo tempo, não
  imprima pelas duas filas juntas.

## Testes (sem impressora)

```bash
cd usb
python3 -m pytest tests/                 # 34 testes: pacotes, cópias, opções, descoberta, endereços
bash tests/filter/run_filter_test.sh     # filtro (mesmo código do BLE)
python3 tests/sim/run_sim.py             # 20 cenários com uma B1 USB simulada (pseudo-terminal)
```

O simulador cria uma árvore sysfs falsa e uma porta serial falsa
(pseudo-terminal) que responde como a B1, e testa desconexões, impressora
ligada depois, tampa aberta, cancelamento e dois trabalhos ao mesmo tempo.

## Estrutura

```
backend/niimbotusb             backend CUPS (Python, só biblioteca padrão)
filter/niimbotb1usb-pdf        filtro PDF principal (tons de cinza)
filter/niimbotb1usb-raster.c   filtro raster (mesmo código do BLE, outro nome)
ppd/Niimbot-B1-USB.ppd         PPD (gerado por tools/gen_ppd.py)
udev/60-niimbot-b1-usb.rules   permissões da porta serial da B1
config/profiles.conf           perfis Standard e Continuous
scripts/                       instalação, fila, diagnóstico, perfis, calibração, remoção
tests/                         unidade, filtro e simulador
```

## Pipeline PDF-first (1.3.0)

Renderização em tons de cinza a até 1624 dpi, correção geométrica antes da binarização, saída a 203 dpi sem dithering. O filtro raster antigo continua disponível para trabalhos raster. Veja [pipeline, diagnóstico e limitações](../shared-documentation/pipeline-pdf.md).

### Texto fino (1.3.0)

Padrão: `RenderProfile=Fine` (185). Outros limiares: Precise (128), Standard (160), Strong (200). DPI físico fixo em 203; renderização interna até 1624 dpi, sem reforço experimental de traços. As opções de qualidade atuam somente no filtro PDF, não no fallback raster.


## Outros projetos

Volte ao [README do branch](../README.md) para navegar até os demais projetos e o APK do Android. O aplicativo Android não é necessário para usar este driver no Linux.
