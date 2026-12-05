# Pipeline PDF-first — 1.3.0

O filtro PDF renderiza em grayscale com Ghostscript a até 1624 dpi, realiza transformações geométricas antes da amostragem por área (BOX), e binariza uma única vez sem dithering. A cabeça física permanece em 203 dpi (384 pontos, cerca de 48 mm). A resolução interna pode ser reduzida para limitar memória. Não há modificação de firmware. O fallback raster antigo é mantido e não recebe as melhorias do filtro PDF.

| RenderProfile | Limiar (0–255) |
|---|---:|
| Precise | 128 |
| Standard | 160 |
| Fine (padrão) | 185 |
| Strong | 200 |

Limiar maior preserva mais pixels cinza, mas pode fechar espaços pequenos. O reforço experimental de traços foi desativado e as opções de DPI interno e de diagnóstico de compressão removidas. O backend usa compressão normal de linhas repetidas; o transporte BLE mantém o modo Compatible para interoperabilidade.

```bash
lp -d Niimbot_B1 -o PageSize=50x30 -o LabelType=Gap -o LengthScale=100 -o RenderProfile=Fine etiqueta.pdf
lp -d Niimbot_B1 -o PageSize=50x150 -o LabelType=Continuous -o LengthScale=50 etiqueta.pdf
```

Inspecione o bitmap antes de imprimir (substitua o nome do filtro no USB por `niimbotb1usb-pdf`):

```bash
python3 filter/niimbotb1-pdf 1 teste teste 1 'LabelType=Gap LengthScale=100' etiqueta.pdf > /tmp/niimbot-final.pbm
```

A versão mantém a compensação de avanço existente e não adiciona reverse feed. A impressão física depende do firmware, temperatura e mídia.
