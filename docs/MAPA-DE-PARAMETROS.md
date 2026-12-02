# Mapa de parâmetros do Cube Baby

Gerado por `scripts/gen-param-map.py` a partir de `variants.py` — não edite à mão.

Endereço ao vivo (RAM, volátil): banco 5, `0x80000000 + slot*16 + offset` (slot A=0, B=1, C=2).
Endereço persistente: banco 5, `slot*16 + offset` (gravado só com `pedal save --yes`, após backup).
Todos os valores são u8, mínimo 0.

## Cube Baby (Guitar) — chip `0x4F06`

Fontes: https://github.com/pferreir/cuvave-midi, https://github.com/wkonda/CubeSuite, https://github.com/MrGariZack/cubecontrol

| Offset | Chave | Rótulo | Máx | Tipo | Liga/desliga | Evidência | Nota |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `0x00` | `type` | Amp type | 8 | select | amp_on | third-party | 9 amp models; vendor names not published in any open source - label them yourself |
| `0x01` | `gain` | Gain | 7 | knob | amp_on | third-party |  |
| `0x02` | `tone` | Tone | 15 | knob | amp_on | third-party |  |
| `0x03` | `reverb` | Reverb | 15 | knob | cab_on | third-party | CubeSuite groups reverb with the CAB module |
| `0x04` | `feedback` | Delay feedback | 127 | knob | mod_on | third-party |  |
| `0x05` | `volume` | Volume | 127 | knob | — | third-party |  |
| `0x06` | `time` | Delay time | 31 | knob | mod_on | third-party |  |
| `0x07` | `mix` | Delay mix | 118 | knob | mod_on | third-party |  |
| `0x08` | `modulation` | Modulation | 15 | knob | mod_on | third-party | bipolar: 0-6 chorus, 7-8 off, 9-15 phaser (manual / cubecontrol) |
| `0x09` | `cabinet` | Cabinet / IR | 8 | select | cab_on | inferred | selects one of the IR slots; meaning of value 0 vs 8 not measured |
| `0x0A` | `cab_on` | CAB / IR section | 1 | switch | — | third-party |  |
| `0x0B` | `mod_on` | MOD / delay section | 1 | switch | — | third-party |  |
| `0x0C` | `amp_on` | AMP / tone section | 1 | switch | — | third-party |  |
| `0x0D–0x0F` | — | não usados (00) | — | — | — | terceiros | nunca escritos |

## Cube Baby AC (Acoustic) — chip `0x4FCE`

Fontes: https://github.com/walbertfreitas/cubebaby-editor

| Offset | Chave | Rótulo | Máx | Tipo | Liga/desliga | Evidência | Nota |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `0x00` | `treble` | Treble | 127 | knob | tone_on | third-party |  |
| `0x01` | `mid` | Mid | 127 | knob | tone_on | third-party |  |
| `0x02` | `bass` | Bass | 127 | knob | tone_on | third-party |  |
| `0x03` | `time` | Time | 127 | knob | amb_on | inferred | ambience; exact DSP meaning inferred from name |
| `0x04` | `mod` | Mod | 15 | knob | amb_on | inferred |  |
| `0x05` | `volume` | Volume | 127 | knob | — | third-party |  |
| `0x06` | `anti_fb` | Anti feedback | 8 | knob | tone_on | third-party |  |
| `0x07` | `space` | Space | 31 | knob | amb_on | inferred |  |
| `0x08` | `comp` | Compressor | 8 | knob | tone_on | third-party |  |
| `0x09` | `ir_cab` | IR cab | 8 | select | ir_on | third-party |  |
| `0x0A` | `ir_on` | IR section | 1 | switch | — | third-party |  |
| `0x0B` | `amb_on` | Ambience section | 1 | switch | — | third-party |  |
| `0x0C` | `tone_on` | Tone section | 1 | switch | — | third-party |  |
| `0x0D–0x0F` | — | não usados (00) | — | — | — | terceiros | nunca escritos |

Presets de fábrica (tabela do CubeSuite, via cubebaby-editor):

```
09 04 32 50 07 64 04 0d 00 01 01 01 01 00 00 00
08 06 60 00 05 64 04 0e 00 02 01 01 01 00 00 00
1d 18 3f 00 07 64 04 0f 00 00 01 01 01 00 00 00
```

## Observações

- **TYPE (Guitar)**: 9 modelos de amplificador; nenhum projeto aberto publica os nomes. Rotule após ouvir:
  `guitar-studio pedal label-type 6 high-gain`. O AI Tone Studio só altera TYPE quando há rótulos.
- **MODULATION (Guitar)**: bipolar — 0–6 chorus, 7–8 desligado, 9–15 phaser. Profundidade crescente
  rumo aos extremos é **inferida**.
- **TIME (Guitar)**: 0–31, escala em ms não calibrada.
- O Cube Baby (Guitar) não tem MID, compressor nem noise gate próprios; o projeto oferece esses
  processamentos no Linux (ver `guitar-studio fx`).
