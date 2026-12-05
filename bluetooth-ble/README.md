# NIIMBOT B1 — driver CUPS Bluetooth LE (`niimbotble` 1.3.0)

Imprime na NIIMBOT B1 pelo Bluetooth Low Energy, pelo CUPS: qualquer programa
que imprime no Linux imprime etiquetas. Evolução do driver 0.2.12; o que muda
na 1.0.0 está no [CHANGELOG](../CHANGELOG.md).

## Identificação

| | |
|---|---|
| Backend | `niimbotble` → `/usr/lib/cups/backend/niimbotble` |
| Endereço da fila | `niimbotble://AA-BB-CC-DD-EE-FF` (MAC com hífens) |
| Filtros | `niimbotb1-pdf`, `niimbotb1-raster` (fallback) → `/usr/lib/cups/filter/` |
| PPD | `Niimbot-B1-BLE.ppd` (`NIMB1BLE.PPD`) → `/usr/share/ppd/` |
| Modelo no CUPS | "NIIMBOT B1 Bluetooth LE (niimbotble) 1.3.0" |
| Fila criada | `Niimbot_B1` |
| Perfis | `/etc/niimbot-b1-ble/profiles.conf`, comando `niimbot-b1-ble-profile` |
| Progresso de trabalhos | `niimbotble-job*.json` na pasta temporária do CUPS |

Nenhum desses nomes é usado pelo driver USB.

## Instalar

```bash
sudo pacman -S --needed cups cups-filters ghostscript python-pillow gcc python bluez bluez-utils python-bleak
sudo systemctl enable --now bluetooth cups
bluetooth-ble/scripts/install.sh
```

Acorde a B1 (botão) antes: o instalador procura a impressora e cria a fila.
Outras distribuições, atualização e remoção:
[installation.md](../shared-documentation/installation.md).

## Usar

```bash
lp -d Niimbot_B1 etiqueta.pdf                               # perfil atual (Standard: 50 x 30 mm)
lp -d Niimbot_B1 -n 5 etiqueta.pdf                          # 5 cópias
lp -d Niimbot_B1 -o PageSize=Custom.40x25mm etiqueta.pdf    # tamanho personalizado
niimbot-b1-ble-profile continuous                           # passa para papel contínuo 50 x 150 mm
niimbot-b1-ble-profile standard                             # volta para etiquetas 50 x 30 mm
```

Perfis, tamanhos, correção de comprimento e papel contínuo:
[media-profiles.md](../shared-documentation/media-profiles.md).

## Opções

| Opção (janela de impressão) | Nome no `lp -o` | Valores (padrão) |
|---|---|---|
| Media Size | `PageSize` | tamanhos prontos ou `Custom.LxCmm` (50x30) |
| Paper Type | `LabelType` | Gap, BlackMark, Continuous, Perforated, Transparent (Gap) |
| Print Density | `Density` | 1–5 (3) |
| Rendering Profile | `RenderProfile` | Precise (128), Standard (160), Fine (185, padrão), Strong (200) |
| Length Correction | `LengthScale` | 25–150 % (100 % Gap; 50 % Continuous) |
| Length Correction - Mode | `LengthMode` | Keep, Shorten (Keep) |
| Continuous Paper - Before First Label | `StartFeed` | 0–20 mm (5) |
| Continuous paper - label length | `ContinuousLength` | Page, Content (Page) |
| Print Speed | `PrintSpeed` | Default, 1, 2, 3 (Default) |
| Bluetooth transfer | `BleTransfer` | Fast, Compatible (Fast) |

Resolução fixa: 203 dpi. Não há opção de alimentação depois da última
etiqueta (os ~17 mm no fim de um trabalho em papel contínuo são do firmware).

## Scripts

| Script | |
|---|---|
| `scripts/install.sh [--no-add-printer]` | compila, instala ou atualiza, atualiza filas, adiciona a impressora |
| `scripts/auto-add-printer.sh [--queue NOME] [--tries N]` | cria a fila ou retoma uma fila pausada, sem perguntas |
| `scripts/rescan-and-add-printer.sh [--queue NOME]` | procura de novo e deixa escolher a impressora |
| `scripts/calibrate.sh [--queue NOME]` | mede `LengthScale`, `LengthMode` e `StartFeed` (3 impressões) |
| `scripts/profile.sh` | o comando `niimbot-b1-ble-profile` (instalado em `/usr/local/bin`) |
| `scripts/fresh-install.sh [--yes] [--no-add-printer]` | remove tudo do BLE, inclusive perfis, e instala de novo |
| `scripts/uninstall.sh [--keep-queues \| --purge] [--yes]` | remove só o driver BLE (pergunta antes) |

As mensagens de `calibrate.sh`, `auto-add-printer.sh` e
`rescan-and-add-printer.sh` estão em inglês, como no 0.2.12.

## Conexão

- Impressora dormindo, desligada ou longe: o trabalho espera e o backend
  procura de novo; imprime assim que a B1 responder ("Waiting for printer").
- Conexão perdida no meio: procura, reconecta e continua só com as etiquetas
  que faltam (ou espera, se a impressora continuou imprimindo sozinha).
- A cada 10 minutos sem progresso o trabalho é devolvido ao CUPS, que o
  reinicia na hora; o progresso salvo evita reimprimir.
- Erros da impressora (tampa aberta, sem etiquetas, bateria fraca…) aparecem
  no status do CUPS e o trabalho continua sozinho depois de resolvidos.
- A fila nunca é pausada por causa da conexão (`printer-error-policy=retry-job`).

Códigos de saída: 0 terminado ou cancelado pelo CUPS; 7 tentar de novo já
(esperando a impressora); 5 o trabalho não pode ser impresso ou foi cancelado
na impressora; 1 erro inesperado ou não é uma B1; 4 endereço inválido.

## Testes (sem impressora)

```bash
cd bluetooth-ble
python3 -m pytest tests/                 # 34 testes: pacotes, cópias, opções, papel contínuo
bash tests/filter/run_filter_test.sh     # filtro: formatos, larguras, resoluções, geometria
python3 tests/sim/run_sim.py             # 55 cenários com uma B1 simulada (Bleak falso)
```

O filtro precisa de `cc` e dos cabeçalhos do CUPS; o simulador não precisa de
Bluetooth. A validação física desta versão ainda está pendente.

## Estrutura

```
backend/niimbotble          backend CUPS (Python + Bleak)
filter/niimbotb1-pdf        filtro PDF principal (tons de cinza)
filter/niimbotb1-raster.c   filtro raster CUPS -> imagem de 1 bit a 203 dpi (compilado na instalação)
ppd/Niimbot-B1-BLE.ppd      PPD (gerado por tools/gen_ppd.py)
config/profiles.conf        perfis Standard e Continuous
scripts/                    instalação, filas, perfis, calibração, remoção
tests/                      unidade, filtro e simulador
tools/gen_ppd.py            gera o PPD
```

## Pipeline PDF-first (1.3.0)

Renderização em tons de cinza a até 1624 dpi, correção geométrica antes da binarização, saída a 203 dpi sem dithering. O filtro raster antigo continua disponível para trabalhos raster. Veja [pipeline, diagnóstico e limitações](../shared-documentation/pipeline-pdf.md).

### Texto fino (1.3.0)

Padrão: `RenderProfile=Fine` (185). Outros limiares: Precise (128), Standard (160), Strong (200). DPI físico fixo em 203; renderização interna até 1624 dpi, sem reforço experimental de traços. As opções de qualidade atuam somente no filtro PDF, não no fallback raster.


## Outros projetos

Volte ao [README do branch](../README.md) para navegar até os demais projetos e o APK do Android. O aplicativo Android não é necessário para usar este driver no Linux.
