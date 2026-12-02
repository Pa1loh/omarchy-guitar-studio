# Protocolo USB/MIDI do Cube Baby

Documento reproduzível do que o projeto usa. Cada item tem um nível de evidência:

| Nível | Significado |
| --- | --- |
| **confirmado** | medido no hardware do mantenedor |
| **terceiros** | confirmado por captura em hardware real publicada por outro projeto |
| **inferido** | derivado de análise estática / nomes, sem medição |
| **experimental** | observado parcialmente |
| **não suportado** | indisponível ou deliberadamente não implementado |

> Até a validação no pedal do mantenedor (ver [MATRIZ-DE-TESTES.md](MATRIZ-DE-TESTES.md)), nada
> aqui está marcado como *confirmado*.

## 1. USB

| Item | Valor | Evidência |
| --- | --- | --- |
| VID:PID | `301a:5555` ("SmartlinkTechnology USB2.0 Device") — **igual para Guitar e AC** | terceiros |
| Classe | class-compliant: UAC (captura 1 canal 48 kHz S16_LE, reprodução 2 canais) + USB-MIDI | terceiros (AC) |
| MIDI | endpoints bulk `0x03` OUT / `0x83` IN, porta ALSA "USB2.0 Device MIDI 1" | terceiros (AC) |
| Driver | `snd-usb-audio` do kernel; sem driver de fabricante | terceiros |

Este projeto fala com o pedal pelo **rawmidi** do ALSA (`/dev/snd/midiC<n>D0`), localizado via sysfs
pelo VID:PID — sem libusb, sem root, só biblioteca padrão do Python.

## 2. Transporte SysEx

```
F0 <payload empacotado em 7 bits> F7
```

Empacotamento: fluxo de bits **LSB-first**; cada byte de 8 bits entra num acumulador e saem fatias
de 7 bits (bit 7 sempre 0); bits restantes saem num byte final. O prefixo `F0 00 32 …` **não** é um
ID de fabricante — é o cabeçalho empacotado. (terceiros: cuvave-midi, cubebaby-editor, cubecontrol)

## 3. Quadro (payload desempacotado)

```
00 59 | CMD u8 | LEN u24 LE | DATA[LEN] | CHK
CHK = ~soma(DATA) & 0xFF        (DATA vazio → 0xFF)
```

Endianness: **little-endian** em todos os campos multibyte (endereços u32, comprimentos u24, floats).

## 4. Comandos

| CMD | Envio | Resposta | Uso no projeto | Evidência |
| --- | --- | --- | --- | --- |
| `0x11` | — | `0x11`: ASCII `"SINCO-CubeBaby"` (19 bytes, preenchido com espaços) + 8 bytes | identificar | terceiros |
| `0x12` | — | `0x12`: 6 bytes (`01 00 00 00 00 00` observado) | status (bruto exibido) | terceiros; significado **desconhecido** |
| `0x23` | banco u8, end u32, len u24 | `0x23`: cabeçalho ecoado + dados | leitura | terceiros |
| `0x22` | banco u8, end u32, len u24, dados | ACK | escrita (lista branca) | terceiros |
| `0x21` | banco u8, end u32 | ACK (até 30 s) | apagar setor de 4 KiB — **só setores de IR** | terceiros |
| `0x24` | banco, end, len u32 | soma 16 bits | **não usado** | terceiros |
| `0x50` | `7F 7F` | — | **não usado** (outros modelos) | inferido |
| `0x00` | — | ACK, `DATA[0]` = status (0 = ok) | — | terceiros |

Tamanho de bloco por chip id: `0x4F06` e `0x4FCE` usam 128 bytes (leituras de 113 = 128 − 15).

## 5. Mapa de memória

| Banco | Endereço | Tamanho | Conteúdo | Acesso no projeto | Evidência |
| --- | --- | --- | --- | --- | --- |
| 0 | `0x2100` | 20 | 5 × u32: versão, **chip id**, `0x30000`, `0x60000`, **base das IRs** | leitura | terceiros |
| 0 | `0x3000` | 1 | USB loopback (0/1) | leitura/escrita | terceiros |
| 0 | `0x69000` + n×`0x1000` | 8 × 4 KiB | IRs (ver §7) | leitura; escrita com `--yes` + backup | terceiros |
| 0 | resto (512 KiB) | — | **firmware** | **bloqueado no código** | terceiros |
| 5 | `0x00` | 48 | presets A/B/C, 16 bytes cada — persistente | leitura; escrita com `--yes` + backup | terceiros |
| 5 | `0x80000000` + slot×16 + off | 1 | mesmo byte, **aplicado ao vivo** (RAM) — **somente escrita**: a leitura devolve zeros no pedal real | escrita 1 byte, offsets 0–12; nunca lido como estado | terceiros (escrita) · **pedal real** (leitura = zeros, 2026-12-02) |

Chip ids: **Cube Baby (Guitar) = `0x4F06`** (decodificado da captura real `003-cubesuite-startup` do
cubecontrol), **Cube Baby AC = `0x4FCE`** (cubebaby-editor). Variantes desconhecidas ficam em modo
somente leitura.

## 6. Presets

Ver [MAPA-DE-PARAMETROS.md](MAPA-DE-PARAMETROS.md). Bytes 13–15 de cada slot: `00` observado, sem uso
conhecido — nunca escritos ao vivo.

Seleção A/B/C: trocar o slot no CubeSuite **não envia nada** (terceiros). Não há comando documentado
para mudar o preset ativo do pedal por USB → **não suportado**; `preset select` escolhe o slot que as
edições ao vivo atingem.

## 7. IRs

Setor de 4 KiB, registro de `0x808` bytes, resto `0xFF`:

| Offset | Tipo | Conteúdo |
| --- | --- | --- |
| 0 | u32 | `01 00 00 00` (fábrica) / `00 00 00 00` (upload) |
| 4 | f32 | "distância" = dial/100 (fábrica 0,52–0,80) — efeito no DSP **desconhecido** |
| 8 | 512 × f32 | amostras a 48 kHz (10,67 ms) |

Escrita: apagar setor (`0x21`) → escrever (`0x22`) → ler de volta e comparar (`0x23`). O projeto faz
backup das 8 IRs antes, reamostra WAVs para 48 kHz e mostra a % de energia preservada. Conversão para
fase mínima (cubebaby-editor) ainda não implementada.

## 8. Sequência de conexão usada

```
→ 0x11            ← "SINCO-CubeBaby…"
→ 0x23 b0 0x2100 20   ← info de flash (chip id, base de IR)
→ 0x12            ← status
```

## 8b. Observações no pedal real (Cube Baby Guitar, chip `0x4F06`, 2026-12-02)

- `identify` → `"SINCO-CubeBaby"` + extra `01 13 14 15 16 17 18 19`; info de flash `0x4F06`,
  `0x30000`, `0x60000`, IR em `0x69000` — **confirma** o mapa de terceiros.
- Status `0x12` → `01 00 00 00 00 00` em todas as leituras, também após escrita ao vivo: **não indica o
  preset ativo** (ver issue #5).
- RAM ao vivo (banco 5, `0x80000000`, 48 bytes) → **sempre zeros**, inclusive logo após uma escrita ao
  vivo confirmada com ACK. A região é tratada como **somente escrita**: o estado ao vivo mostrado pelo
  projeto é uma **estimativa** (presets salvos + edições enviadas e confirmadas nesta conexão USB),
  reiniciada a cada reconexão. Mexer nos knobs do próprio pedal não é visível por USB.
- Leituras longas (backup das 8 IRs, 290 leituras de 113 bytes): de vez em quando a resposta não chega
  (3 em 290; duas vezes no deslocamento `0xA98` de um setor). Reenviar a mesma leitura funciona na hora →
  leituras têm até 2 novas tentativas. **Escritas nunca são repetidas.**
- Presets salvos lidos com sucesso (backup `original` local, não publicado).

## 9. Desconhecido / não implementado

- Significado dos 6 bytes de status e dos 8 bytes extras do identify.
- Eventos de footswitch e potenciômetros físicos chegando por MIDI: **não observados** em nenhuma
  fonte. A ferramenta `guitar-studio midi monitor` existe para essa captura passiva com o hardware.
- Comando para trocar o preset ativo.
- Escala do TIME do delay em ms; significado de CABINET = 0 vs 8.
- Atualização de firmware: deliberadamente fora do escopo.

## Reproduzir

```bash
guitar-studio pedal info --json        # identify + info de flash + variante
guitar-studio pedal inspect --json     # todas as regiões documentadas
guitar-studio midi history -n 50       # cada quadro TX/RX decodificado
guitar-studio midi monitor             # escuta passiva (feche outros programas MIDI)
python3 reverse-engineering/tools/decode_capture.py captura.pcapng   # usbmon → quadros
```
