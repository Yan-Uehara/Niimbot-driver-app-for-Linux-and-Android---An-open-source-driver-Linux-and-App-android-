# Perfis de mídia, tamanhos e ajustes de impressão

Tudo aqui vale igual para os dois drivers. Nos comandos, troque `ble` por
`usb` (e a fila `Niimbot_B1` por `Niimbot_B1_USB`) para o driver USB.

## Perfis

| Perfil | Tamanho | Tipo de papel | Correção de comprimento | Antes da 1ª etiqueta |
|---|---|---|---|---|
| **Standard** (padrão) | 50 × 30 mm | Etiquetas com intervalo (`Gap`) | 100 % | — (só vale em papel contínuo) |
| **Continuous** | 50 × 150 mm | Papel contínuo (`Continuous`) | 50 % | 5 mm |

A resolução é sempre 203 dpi e não faz parte dos perfis.
Uma fila nova já começa no perfil Standard.

### Usar

```bash
niimbot-b1-ble-profile                    # mostra o perfil atual de cada fila
niimbot-b1-ble-profile list               # lista os perfis e o que cada um muda
niimbot-b1-ble-profile continuous         # passa todas as filas BLE para papel contínuo
niimbot-b1-ble-profile standard           # volta para as etiquetas 50 x 30 mm
niimbot-b1-ble-profile continuous --queue Niimbot_B1   # só esta fila
```

`padrao` e `continuo` funcionam como sinônimos. O comando pede a senha do
`sudo` para gravar na fila.

O que acontece ao aplicar um perfil:

- as opções do perfil viram os **padrões da fila** no CUPS (`lpadmin`), que
  ficam gravados no PPD da fila em `/etc/cups/ppd/` e continuam valendo depois
  de reiniciar o CUPS ou o computador, até você aplicar outro perfil;
- **só as opções do perfil mudam**: densidade, velocidade, modo da correção e
  o resto ficam como estavam (o perfil Standard, por exemplo, não mexe no
  `StartFeed` que você deixou para o papel contínuo);
- as suas preferências pessoais (`lpoptions`) para essas mesmas opções são
  apagadas, para não esconderem o perfil.

O comando mostra "perfil personalizado" quando a fila não bate com nenhum
perfil (por exemplo, depois de mudar o tamanho na mão). `standard` volta tudo
ao normal.

### Editar ou criar perfis

Os perfis ficam em `/etc/niimbot-b1-ble/profiles.conf` (ou
`/etc/niimbot-b1-usb/profiles.conf`):

```ini
[standard]
description=Etiquetas padrão 50 x 30 mm, com intervalos (padrão)
PageSize=50x30
LabelType=Gap
LengthScale=100

[continuous]
description=Papel térmico contínuo 50 x 150 mm
PageSize=50x150
LabelType=Continuous
StartFeed=5
LengthScale=50
```

Você pode mudar valores ou acrescentar perfis (por exemplo `[pequena]` com
`PageSize=40x30`). Opções aceitas: `PageSize`, `LabelType`, `LengthScale`,
`LengthMode`, `StartFeed`, `ContinuousLength`, `Density`, `PrintSpeed`. Os
valores têm de existir no PPD (os tamanhos da lista, não tamanhos
personalizados); um valor que a fila não aceita é avisado e ignorado.

O instalador nunca sobrescreve um `profiles.conf` que você editou: a versão
nova fica ao lado, como `profiles.conf.new`. O desinstalador só apaga a pasta
com `--purge`.

## Tamanhos

Tamanhos prontos: rolos de 50 mm (15, 20, 25, 30, 40, 50, 60, 70, 80, 100 e
150 mm de comprimento), 40 mm (20, 30, 40, 60), 30 mm (15, 20, 30), 25 mm
(15, 25) e 20 mm (10, 20).

**Tamanho personalizado**, por trabalho:

```bash
lp -d Niimbot_B1 -o PageSize=Custom.40x25mm etiqueta.pdf
lp -d Niimbot_B1 -o PageSize=Custom.50x200mm -o LabelType=Continuous -o LengthScale=50 recibo.pdf
```

Na janela de impressão do GNOME/KDE escolha "Personalizado"/"Custom" no
tamanho do papel. Largura e comprimento vão de 10 × 5 mm até 1000 × 1000 mm.

Como uma página vira etiqueta (sempre a 203 dpi, sem esticar nem achatar):

1. A página é gerada no tamanho pedido, com a proporção dela.
2. Se for **mais larga que o papel (50 mm)** e a altura couber no papel, ela é
   **girada 90°**: é o que acontece com 80 × 48 mm, que sai como uma etiqueta
   de 48 mm de largura por 80 mm de comprimento.
3. Se tiver até 50 mm de largura, só as margens laterais em branco que passam
   dos 48 mm imprimíveis são descartadas (nada é reduzido). Se houver conteúdo
   fora dos 48 mm, a página é reduzida por igual até caber.
4. Se não couber de jeito nenhum (por exemplo 80 × 80 mm), ela é **reduzida por
   igual**, mantendo a proporção, até a largura de 48 mm, e o log do CUPS avisa.
5. Etiquetas mais estreitas que a cabeça (rolos de 20 a 40 mm) saem
   centralizadas.

Um documento num tamanho diferente do papel escolhido é encaixado pelo CUPS
(o `pdftopdf` pode girá-lo e ajustá-lo à página). Para não haver encaixe,
imprima com o tamanho do próprio documento (`-o PageSize=Custom.LxCmm`).

## Correção de comprimento (`LengthScale`, "Length Correction")

Padrão **100 % para Gap**, **50 % no perfil Continuous**; ajustável de 25 % a 150 %. **100 % = sem correção**. Ao mudar apenas LabelType no diálogo do CUPS, selecione também LengthScale ou use o script de perfil.

A sua B1 avança o papel cerca do dobro do previsto para cada linha da imagem,
então uma etiqueta sem correção sairia com o dobro da altura. Com 50 % o
driver manda metade das linhas e a etiqueta sai no tamanho certo.

- É aplicada **uma vez só**, depois de todo o resto (nunca vira 25 %).
- Mexe só no comprimento; a largura nunca muda.
- O modo (`LengthMode`, "Length Correction - Mode") diz como ela é aplicada:
  - `Keep` (padrão): a imagem é comprimida dentro da etiqueta e o comprimento
    da etiqueta é mantido — para impressoras que param no fim da etiqueta;
  - `Shorten`: a etiqueta enviada fica mais curta — para impressoras que
    imprimem todas as linhas recebidas.
  Se sobrar papel em branco depois de cada etiqueta, troque para `Shorten`;
  se o fim da etiqueta for cortado, use `Keep`. A calibração descobre isso.

```bash
sudo lpadmin -p Niimbot_B1 -o LengthScale=100 -o LengthMode=Keep   # padrão Gap
lp -d Niimbot_B1 -o LengthScale=100 teste.pdf                      # só neste trabalho
```

Uma B1 com firmware original que já imprime no tamanho certo precisa de
`LengthScale=100`.

## Papel contínuo — antes da primeira etiqueta (`StartFeed`)

Padrão **5 mm**, de 0 a 20 mm. Só em papel contínuo
(`LabelType=Continuous`).

Antes de imprimir, a B1 puxa o papel um pouco para trás; sem uma margem, o
começo da primeira etiqueta seria impresso onde ainda não há papel e sairia
cortado. O `StartFeed` desce o começo da impressão por essa distância.

- Só antes da **primeira etiqueta** de cada tarefa (as cópias seguintes saem
  encostadas). Se a conexão cair e o trabalho for retomado, a etiqueta
  retomada é a primeira da nova tarefa e recebe a margem de novo.
- Em milímetros reais no papel, com qualquer correção de comprimento.
- Não redimensiona a imagem e não depende do `LengthScale`.
- Topo ainda cortado: aumente (`sudo lpadmin -p Niimbot_B1 -o StartFeed=7`).
  Espaço demais no começo: diminua.

## Depois da última etiqueta

Não há ajuste. No fim de um trabalho em papel contínuo, a B1 avança sozinha
cerca de 17 mm para a impressão passar da serrilha. Isso é do firmware e é o
comportamento esperado. O driver não recua o papel, não manda alimentação
negativa e não acrescenta páginas para compensar.

## Outras opções

| Opção | Valores (padrão) |
|---|---|
| `Density` (Print Density) | 1 a 5 (3). O firmware original da B1 ignora; o firmware desbloqueado usa |
| `LabelType` (Paper Type) | `Gap`, `BlackMark`, `Continuous`, `Perforated`, `Transparent` (`Gap`). Uma B1 que respeita o RFID do rolo só aceita os tipos que o rolo permite |
| `ContinuousLength` | `Page` (tamanho da página) ou `Content` (corta o branco acima e abaixo do conteúdo, deixa 1 mm) (`Page`) |
| `PrintSpeed` | `Default` (não envia nada), 1, 2, 3 |
| `BleTransfer` (só Bluetooth) | `Fast` (várias linhas por pacote) ou `Compatible` (uma linha por pacote) (`Fast`) |

Cópias: `lp -n 3 …` manda a etiqueta uma vez com a contagem 3 para a
impressora (nunca 3 × 3). Várias páginas saem na ordem, numa tarefa só.

## Calibração

```bash
bluetooth-ble/scripts/calibrate.sh          # ou usb/scripts/calibrate.sh
```

Três impressões curtas em papel contínuo, com uma régua:

1. **Comprimento**: imprime a régua sem correção; você mede a distância entre
   as linhas 0 e 50 (ou 0 e 10) e o script calcula o `LengthScale`.
2. **Conferência**: imprime de novo com a correção; descobre o
   `LengthMode` e ajusta o valor fino.
3. **Topo**: imprime uma régua no começo da etiqueta; você diz qual número
   ficou na borda de cima e o script calcula o `StartFeed`.

No fim grava os valores na fila e, se você quiser, também no `profiles.conf`.
</content>
</invoke>
<invoke name="Bash">
<parameter name="command">cd /home/claude/dist/niimbot-b1-linux-drivers && grep -n "ParamCustomPageSize" bluetooth-ble/ppd/Niimbot-B1-BLE.ppd; grep -n "Content\|1 mm\|keep" bluetooth-ble/backend/niimbotble | grep -i "trim\|content" | head -5