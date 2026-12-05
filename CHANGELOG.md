# 1.3.0

- Correct Gap defaults to 100%; continuous preset retains 50%.
- Keep threshold profiles; disable experimental stroke recovery and fix normal row compression and internal rendering resolution.
- Migrate older factory Gap defaults; preserve other calibration.

# 1.2.0 — texto fino

- Perfis de binarização Precise (128), Standard (160), Fine (185, padrão) e Strong (200).
- Reforço seletivo de traços fracos Off/Subtle (padrão)/Strong; recuperação de cristas de contraste com continuidade local, sem dilatação global.
- Renderização interna 812/1218/1624 dpi (padrão), mantendo 203 dpi físicos.
- Preflight opcional via pdfinfo (Poppler) reduz a resolução interna em páginas grandes; 812 dpi permanece o mínimo.
- Mesma calibração, metadados PBM, alimentação, cópias e protocolo USB/BLE. Fallback raster inalterado.

# 1.1.0 — pipeline PDF-first

- Filtros PDF independentes para USB e BLE: 812 dpi grayscale, BOX, limiar único sem dithering.
- Correção LengthScale aplicada no filtro; metadados PBM impedem nova escala no backend.
- Preserva perfis, StartFeed, Keep/Shorten, cópias e lógica de retomada.
- Opção RowCompression=Off para diagnóstico de linhas repetidas.
- Instalação e remoção dos novos filtros, fallback raster e dependências Ghostscript/Pillow.
- Validação física e roteamento CUPS da nova versão ainda pendentes.

# Changelog

## 1.0.0 — 2026-11-30

Primeira versão "de produção": o pacote passa a ter dois drivers CUPS
independentes, um para Bluetooth LE (evolução do 0.2.12) e um novo para USB.

### Organização do pacote

- Um único ZIP com `bluetooth-ble/`, `usb/` e `shared-documentation/`. Cada
  driver tem backend, filtro, PPD, configuração, scripts, documentação e
  testes próprios, e nomes únicos (veja a tabela no [README](README.md)).
- Documentação em português: `README.md`, este changelog,
  `RELATORIO-DE-TESTES.md`, `shared-documentation/installation.md`,
  `troubleshooting.md`, `media-profiles.md`, e um `README.md` por driver
  (substitui o `README.txt` do 0.2.12).

### Bluetooth LE (`niimbotble` 1.0.0)

#### Removido

- **Opção de resolução.** A janela de impressão não mostra mais "Resolution".
  A resolução é fixa em 203 dpi: o PPD mantém `*DefaultResolution: 203dpi`
  (sem menu) e cada tamanho de página envia `HWResolution[203 203]`, então o
  Ghostscript sempre gera 203 × 203 dpi.
- **"Feed After Last Label" (`EndFeed`) eliminado por completo**: do PPD, do
  backend (código de alimentação final e de remoção de margem do fim), da
  calibração e da documentação. Um `EndFeed` que venha de uma fila antiga ou
  de `-o EndFeed=…` é ignorado. Os ~17 mm que a B1 avança no fim de um
  trabalho em papel contínuo são do firmware e ficam como estão.
- **Valores negativos de `StartFeed`** (que tiravam margem do topo): eram uma
  compensação negativa. Agora `StartFeed` vai de 0 a 20 mm.
- Passo "fim da etiqueta" da calibração (media o `EndFeed`).

Não foi implementado (de propósito): recuo de papel, alimentação negativa,
páginas em branco de compensação, mudanças em `PageEnd`/`PrintEnd`.

#### Alterado

- **Correção de comprimento (`LengthScale`) com padrão de 50 %** (era 100 %).
  Rótulos "Length Correction", "50% (default)" e "100% (no correction)";
  continua de 25 % a 150 %. É aplicada uma única vez, só no comprimento
  (testes garantem que nunca vira 25 % e que a largura não muda).
- **"Continuous Paper - Before First Label" (`StartFeed`) com padrão de
  5 mm** (era 0). Só em papel contínuo e só antes da primeira etiqueta de cada
  tarefa de impressão. É contado em milímetros reais no papel: entra antes da
  correção de comprimento e não redimensiona a imagem.
- `LengthMode` continua com padrão `Keep` (como no 0.2.12), rotulado agora
  "Length Correction - Mode".
- **PPD renomeado** de `Niimbot-B1-BLE-50x30.ppd` para `Niimbot-B1-BLE.ppd`
  (`NIMB1BLE.PPD`, apelido "NIIMBOT B1 Bluetooth LE (niimbotble) 1.0.0"). O
  instalador apaga o arquivo antigo e passa as filas para o novo.
- **Tamanhos personalizados funcionam em qualquer largura e comprimento**
  (até 1000 × 1000 mm no PPD). Antes, uma largura acima de 50 mm fazia o
  Ghostscript trocar o tamanho pedido por outro, e larguras acima de 48 mm
  eram cortadas. Agora o filtro:
  - gira 90° uma página mais larga que o papel (50 mm) quando a altura dela
    cabe no papel;
  - em páginas de até 50 mm, descarta as margens laterais em branco que
    passam dos 48 mm imprimíveis, sem reduzir nada;
  - reduz por igual (mesma escala nas duas direções) só o que não couber de
    jeito nenhum, e avisa no log do CUPS;
  - centraliza larguras menores que a cabeça.
  Nunca estica, achata ou corta conteúdo.
- **Filtro reescrito** com um bitmap genérico (reamostragem para 203 dpi que
  preserva linhas de 1 ponto, rotação, detecção de margens).
- `install.sh`: mensagens em português; atualiza as filas mantendo as
  configurações delas e mostra o que manteve; valores que ainda eram o padrão
  de fábrica antigo (`LengthScale=100`, `StartFeed=0`) passam para os padrões
  novos, com aviso e o comando para voltar; instala os perfis.
- `uninstall.sh` e `fresh-install.sh` removem **só** arquivos e filas do
  driver BLE, pelos nomes. No 0.2.12, `--purge` apagava qualquer `*niimbot*`
  das pastas do CUPS e qualquer fila NIIMBOT, o que removeria o driver USB.
- `calibrate-continuous.sh` virou `calibrate.sh`, com 3 passos (comprimento,
  conferência, topo). Pode gravar o resultado também nos perfis.
- `rescan-and-add-printer.sh` e `auto-add-printer.sh` usam o PPD novo.

#### Novo

- **Perfis de mídia** *Standard* (padrão) e *Continuous*, definidos em
  `/etc/niimbot-b1-ble/profiles.conf` e aplicados com `niimbot-b1-ble-profile`.
  Gravam os padrões da fila no CUPS (sobrevivem a reinícios), só mexem nas
  opções do perfil e não dependem de nada externo. Veja
  [media-profiles.md](shared-documentation/media-profiles.md).

#### Mantido

Protocolo Bluetooth, reconexão automática, retomada sem reimprimir,
cópias contadas uma vez, tipos de papel (Gap, BlackMark, Continuous,
Perforated, Transparent), densidade, velocidade, `ContinuousLength`,
`BleTransfer`, códigos de saída e política `retry-job`.

### USB (`niimbotusb` 1.0.0) — novo

- Backend próprio, sem nada do Bluetooth e só com a biblioteca padrão do
  Python. A B1 (`3513:0002`) aparece no Linux como porta serial CDC-ACM
  (`/dev/ttyACMn`); o backend a abre em modo bruto a 115200 baud e fala o
  mesmo protocolo NIIMBOT do Bluetooth, com a mesma sequência de comandos da
  B1. Nenhum comando foi inventado: a base está em
  [usb/README.md](usb/README.md#como-o-driver-usb-fala-com-a-b1).
- Descoberta pelo sysfs (fabricante, produto, número de série, porta), sem
  `lsusb` nem libusb. Endereços: `niimbotusb://B1?serial=…`, `?port=…`,
  `?device=/dev/ttyACMn` ou `niimbotusb://B1` (primeira B1).
- Abertura exclusiva (`flock` + `TIOCEXCL`): dois trabalhos nunca escrevem
  juntos; o segundo espera a vez. A porta é liberada no fim de cada tentativa.
- Espera a impressora (cabo solto, desligada, sem resposta), retoma depois de
  uma desconexão sem reimprimir etiquetas (progresso salvo por trabalho),
  mostra erros da impressora no status do CUPS, aceita o cancelamento pelo
  botão da impressora.
- `niimbotusb --probe`: conversa com a B1 sem imprimir (modelo, bateria,
  firmware, hardware).
- Filtro `niimbotb1usb-raster` (mesmo código do BLE) e `Niimbot-B1-USB.ppd`
  com as mesmas opções e padrões do BLE, menos `BleTransfer`.
- Regra udev `60-niimbot-b1-usb.rules`: porta do grupo do CUPS, modo 0660,
  `uaccess` para o usuário logado e `ID_MM_DEVICE_IGNORE` para o ModemManager
  não mexer na porta. Nenhum módulo do kernel é desativado (o `usblp` só se
  liga a interfaces de classe impressora e não disputa a porta).
- Scripts: `install.sh`, `add-printer.sh`, `uninstall.sh`, `calibrate.sh`,
  `inspect-usb.sh` (diagnóstico só de leitura) e o comando
  `niimbot-b1-usb-profile`.

### Testes

- BLE: 34 testes de unidade (novos: padrões 50 % e 5 mm, ausência de
  `EndFeed`, `StartFeed` só na primeira cópia, correção aplicada uma vez),
  testes do filtro com casos de geometria (girar, reduzir, margens,
  centralizar) e 55 cenários com uma B1 simulada.
- USB: 34 testes de unidade (com descoberta por sysfs falso) e 20 cenários
  com uma B1 USB simulada numa pseudo-porta serial (cabo solto no meio do
  trabalho, impressora ligada depois, tampa aberta, cancelamento, dois
  trabalhos ao mesmo tempo, URI inválida, modelo errado…).
- Integração com CUPS 2.4 real: instalação, atualização, remoção e
  reinstalação de cada driver com o outro instalado, perfis, tamanhos
  personalizados, impressão pelas duas filas.
- Nenhum teste numa B1 física. Detalhes em
  [RELATORIO-DE-TESTES.md](RELATORIO-DE-TESTES.md).

### Notas para quem vem do 0.2.12

- Rode `bluetooth-ble/scripts/install.sh`. A fila `Niimbot_B1` continua com o
  mesmo nome e endereço; ganha o PPD novo e mantém o que você configurou
  (por exemplo o seu `LengthScale=50` e o `LengthMode` da calibração).
- `EndFeed` some da fila. Em papel contínuo, sobram os ~17 mm do firmware no
  fim do trabalho: é o comportamento esperado agora.
- Se a sua fila tinha um `StartFeed` negativo, ele não existe mais e a fila
  fica com o padrão de 5 mm; ajuste com
  `sudo lpadmin -p Niimbot_B1 -o StartFeed=N` (0 a 20).
- As mensagens da calibração e da busca por Bluetooth continuam em inglês,
  como no 0.2.12.

## Histórico 0.2.x (Bluetooth LE)

- **0.2.12** — `StartFeed` (papel contínuo, topo cortado); `EndFeed` aceitando
  valores negativos; alimentações em milímetros reais com qualquer
  `LengthScale`; calibração em 4 passos que descobre o `LengthMode`
  imprimindo primeiro com `Shorten`. Correção: o instalador perdia padrões
  negativos ao atualizar uma fila.
- **0.2.11** — `LengthScale` até 25 % e `LengthMode=Keep` para B1 que imprime
  o dobro do tamanho e para no comprimento da etiqueta; tarefa fechada só
  quando a impressora informa a última etiqueta impressa e alimentada; várias
  linhas por escrita Bluetooth (`BleTransfer`).
- **0.2.10** — etiquetas perdidas quando a conexão caía no envio; páginas que
  esperam espaço na impressora; busca lista só B1; até 9999 cópias; trabalhos
  acima de 65535 etiquetas cancelados com mensagem; reinício do CUPS sem
  systemd.
- **0.2.9** — contagem de pontos por terço da cabeça (formato da B1) em cada
  linha, que causava impressões esticadas; espera o tamanho de pacote
  Bluetooth negociado; opção `PrintSpeed`.
- **0.2.8** — tipos de papel contínuo e perfurado; `EndFeed`;
  `ContinuousLength`; `LengthScale`; filtro reamostra páginas fora de 203 dpi;
  tamanhos para rolos de 20 a 50 mm; scripts de remoção, reinstalação e
  calibração.
- **0.2.7** — reconexão e retomada automáticas, progresso por trabalho, tabela
  de erros corrigida.
- **0.2.6** — cópias não multiplicadas (N × N), um alinhamento por trabalho.
- **0.2.3** — MAC com hífens no endereço da fila.
</content>
</invoke>
<invoke name="Bash">
<parameter name="command">cd /home/claude/dist/niimbot-b1-linux-drivers && grep -n "StartFeed\b" bluetooth-ble/backend/niimbotble | grep -iE "number|parse|START_FEED" | head; python3 -c "
import importlib.util,importlib.machinery,sys
sys.path.insert(0,'bluetooth-ble/backend')
l=importlib.machinery.SourceFileLoader('nb','bluetooth-ble/backend/niimbotble'); s=importlib.util.spec_from_loader('nb',l); m=importlib.util.module_from_spec(s); l.exec_module(m)
import inspect
print([n for n in dir(m) if 'setting' in n.lower() or 'parse' in n.lower()])
"