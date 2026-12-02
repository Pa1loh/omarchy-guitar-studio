# JBL Boombox 4

A investigação anterior em `~/bb4diag/` foi preservada e usada como base (não foi modificada).

## Implementado (somente leitura)

| Recurso | Como | Observação |
| --- | --- | --- |
| Detecção USB `0ecb:214e` | sysfs | só aparece com a caixa em **modo USB** |
| Revisão de firmware USB | `bcdDevice` (ex.: 1.09) | é a revisão do descritor, não a versão do app JBL |
| Interfaces | sysfs | HID + Audio Control + Audio Streaming |
| Sink do PipeWire | `pw-dump` (vendor/product id do device) | escolhido automaticamente como saída se presente |
| Bluetooth: pareada/conectada | `bluetoothctl info` | o MAC **nunca** é exibido nem gravado |
| Bateria | BlueZ `Battery1` quando disponível | via Bluetooth; o USB não transporta bateria |

## Transporte USB-C × Bluetooth (v0.2.0)

`guitar-studio jbl connect usb|bluetooth|auto`, aba **JBL** do painel. Detalhes, investigação de
codecs/LE Audio, perfis e Latency Lab: [LATENCIA-BLUETOOTH.md](LATENCIA-BLUETOOTH.md).

| Recurso | Como |
| --- | --- |
| Codecs | lidos dos perfis A2DP que a caixa anunciou (`EnumProfile` do PipeWire); troca com `pactl set-card-profile`, com backup |
| LE Audio / LC3 | diagnóstico somente leitura; hoje bloqueado (BlueZ sem BAP; caixa sem PACS/ASCS) |
| Latência | medida acusticamente com o microfone (Fifine), nunca estimada como se fosse medida |

## Não implementado (de propósito)

| Recurso | Motivo |
| --- | --- |
| Equalizador | Protocol 4 (`00 DD`, feature `0E02`) é conhecido só por análise de APK (openjbl); escrever comandos BLE não validados nesta unidade violaria a regra de "só funcionalidades comprovadas" |
| Controle de energia | sem comando documentado |
| Volume pelo HID / UAC | a caixa tem falha intermitente ligada a mudanças de volume; o projeto **não toca** no volume da JBL, só no volume do próprio fluxo (com rampa e teto) |
| Atualização de firmware | proibido pelo escopo |
| GATT ExcelPoint (omarchy-batteries) | é o protocolo de modelos anteriores (Charge 5, Boombox 3); a Boombox 4 usa Protocol 4 |

## Uso

```bash
guitar-studio jbl status
guitar-studio jbl battery
guitar-studio start                 # JBL USB é a saída automática quando presente
guitar-studio start --output <sink> # qualquer outra saída (recomendado para sessões longas)
```

Modo seguro: ver [SEGURANCA.md](SEGURANCA.md). Se a JBL falhar: `guitar-studio panic`, depois
registre com `guitar-studio logs` e anote o horário — não tente reproduzir.
