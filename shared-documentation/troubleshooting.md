# Solução de problemas

## Primeiro: onde ver o que aconteceu

```bash
lpstat -p -l                         # estado das filas e a última mensagem do driver
lpstat -o                            # trabalhos na fila
sudo cupsctl --debug-logging         # liga o log detalhado (desliga com --no-debug-logging)
sudo tail -f /var/log/cups/error_log # ou: journalctl -u cups -f
```

As mensagens do driver (em inglês, como as do próprio CUPS) começam com o
nome do backend. Exemplos: "Waiting for printer (…)", "Printing label 2 of
5", "Printer reports: cover open", "Resuming job: 2 of 5 label(s) were
already printed". No log detalhado, o filtro diz o que fez com cada página
("as is", "turned 90 degrees…", "reduced to the head width").

## Tamanho da impressão

| Sintoma | O que fazer |
|---|---|
| Sai com o **dobro** da altura | `LengthScale` está em 100: `sudo lpadmin -p FILA -o LengthScale=50` |
| Sai com a **metade** da altura | a sua B1 não precisa de correção: `-o LengthScale=100` |
| Um pouco maior ou menor que o certo | rode `scripts/calibrate.sh`, que mede e ajusta o valor fino |
| Papel em branco depois de **cada** etiqueta | a impressora imprime todas as linhas: `-o LengthMode=Shorten` |
| Fim da etiqueta cortado | a impressora para no fim da etiqueta: `-o LengthMode=Keep` |
| Largura errada | a largura nunca é corrigida; confira o tamanho escolhido e o rolo |

O `LengthScale` é aplicado uma vez só. Se você mudar o tamanho no programa
e também no driver, cada um age uma vez: confira os dois.

## Papel contínuo

- **Começo da primeira etiqueta cortado**: aumente o "Continuous Paper -
  Before First Label": `sudo lpadmin -p FILA -o StartFeed=7` (padrão 5).
- **Espaço em branco demais antes da primeira etiqueta**: diminua o
  `StartFeed` (0 a 20 mm).
- **Cerca de 17 mm de papel depois do último trabalho**: normal. É a B1 que
  avança sozinha para a impressão passar da serrilha; o driver não compensa.
- **A impressora procura um intervalo e desperdiça papel**: a fila está com
  `LabelType=Gap`. Use o perfil contínuo: `niimbot-b1-ble-profile continuous`.
- **"This job cannot be printed with these settings" ao escolher Contínuo**:
  uma B1 que respeita o RFID do rolo só aceita os tipos que o rolo permite.

## Tamanhos personalizados

- **Saiu girado**: a página era mais larga que 50 mm e cabia deitada. É o
  esperado (a impressora só tem 48 mm de largura).
- **Saiu menor**: a página não cabia nem deitada (por exemplo 80 × 80 mm) e
  foi reduzida por igual. O log do CUPS mostra um aviso. Faça a etiqueta com
  no máximo 48 mm de conteúdo na largura.
- **Saiu encaixado num tamanho diferente**: o documento tem um tamanho e a
  fila outro; o CUPS encaixa um no outro. Imprima com o tamanho do
  documento: `-o PageSize=Custom.LARGURAxALTURAmm`.

## Janela de impressão

- **Ainda aparece "Resolution" ou "Feed After Last Label"**: o programa
  guardou as opções antigas. Feche e abra o programa de novo. Para conferir a
  fila: `lpoptions -p FILA -l` (não deve listar `Resolution` nem `EndFeed`).
- **O perfil não "pega"**: preferências pessoais têm prioridade sobre a fila.
  Aplicar o perfil já remove as suas para as opções dele; confira com
  `lpoptions -p FILA` e remova outras com `lpoptions -p FILA -r Opção`.

## O trabalho fica esperando ("Waiting for printer")

Os dois drivers **esperam a impressora** em vez de falhar: o trabalho
continua sozinho quando ela aparecer, e a fila nunca é pausada por isso. Se
a conexão cair no meio, só as etiquetas que faltam são impressas.

### Bluetooth LE

- A B1 está dormindo ou desligada: aperte o botão.
- Está conectada ao aplicativo do celular: uma B1 conectada ao celular não
  aparece para o computador. Desconecte no aplicativo.
- `systemctl status bluetooth` deve estar ativo, e `bluetoothctl show` deve
  mostrar `Powered: yes`.
- `lpinfo -v | grep niimbotble` não lista nada: o Bleak não está instalado
  para o Python do sistema (veja installation.md) ou o backend não está em
  `/usr/lib/cups/backend` com permissão 0755.
- Fila criada à mão com dois-pontos no MAC: use hífens
  (`niimbotble://08-06-04-5A-C0-23`).

### USB

Rode o diagnóstico e leia (ou mande) a saída:

```bash
usb/scripts/inspect-usb.sh            # só leitura
usb/scripts/inspect-usb.sh --probe    # também conversa com a impressora, sem imprimir
```

| Mensagem | Causa provável |
|---|---|
| `no NIIMBOT B1 on USB (unplugged, off, …)` | impressora desligada, cabo só de carga, ou a B1 não criou uma porta serial (veja abaixo) |
| `/dev/ttyACM0 does not exist` | a impressora foi desligada ou desconectada |
| `no permission to open /dev/ttyACM0` | regra udev ausente ou impressora conectada antes da instalação: rode `usb/scripts/install.sh` de novo e reconecte o cabo |
| `… is in use by another program` | outro programa abriu a porta (`sudo lsof /dev/ttyACM*`). O ModemManager é ignorado pela regra udev |
| `… is in use by another print job` | outra fila está imprimindo na mesma B1; este trabalho espera a vez |
| `no answer from the printer` | a B1 está dormindo ou ocupada; aperte o botão |
| `reports model id …, not B1` | o aparelho em `3513:0002` não é uma B1; nada é impresso |

**Não aparece `/dev/ttyACM*`**: confira `lsmod | grep cdc_acm` e
`sudo dmesg | tail` logo depois de conectar. O driver supõe que a B1 aparece
como porta serial CDC-ACM; se o `inspect-usb.sh` mostrar a impressora sem
nenhuma interface ligada ao `cdc_acm`, a sua B1 usa outro tipo de interface e
o driver USB ainda não funciona com ela. Mande a saída do `inspect-usb.sh`
— não adianta desativar módulos do kernel.

**Grupo da regra udev**: o instalador usa o grupo do CUPS (dono de
`/var/spool/cups/tmp`). Confira com
`ls -l /dev/ttyACM*` (grupo e `crw-rw----`) e
`grep GROUP /etc/udev/rules.d/60-niimbot-b1-usb.rules`.

## Erros da impressora

"Printer reports: cover open / no labels loaded / low battery / …": resolva na
impressora; o trabalho continua sozinho. Cancelar no botão da impressora
cancela o trabalho no CUPS.

## Os dois drivers instalados

São filas diferentes (`Niimbot_B1` para Bluetooth e `Niimbot_B1_USB` para
USB). Imprima pela fila da conexão que estiver usando. A B1 não deve estar
conectada pelos dois ao mesmo tempo durante uma impressão.

## Recomeçar do zero

```bash
bluetooth-ble/scripts/fresh-install.sh      # BLE: remove tudo dele (inclusive perfis) e instala
usb/scripts/uninstall.sh --purge && usb/scripts/install.sh
```

Nenhum dos dois mexe no outro driver.
</content>
</invoke>
