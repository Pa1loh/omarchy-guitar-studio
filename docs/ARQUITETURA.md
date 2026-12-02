# Arquitetura

```
┌───────────── Omarchy shell (Quickshell) ─────────────┐
│ qml/Panel.qml  bar widget + painel (4 abas)          │
│ qml/Knob.qml   knob rotativo                         │
└──────────────┬───────────────────────────────────────┘
               │ Process → `bin/guitar-studio … --json` (JSON / JSON lines)
┌──────────────▼───────────── backend/guitar_studio ───────────────────────┐
│ cli.py            interface de primeira classe, um comando por ação       │
│ cubebaby/         protocol (framing) · pedal (lista branca) · variants    │
│                   (mapas) · session (abrir, histórico, backup) · ir · mock│
│ midi/rawmidi.py   /dev/snd/midiC*D* sem dependências                      │
│ devices/usb.py    sysfs: VID:PID, interfaces, endpoints, cards (sem serial)│
│ audio/            pipewire (pw-dump/cli/link) · monitor (supervisor) ·    │
│                   analysis (medidor/afinador) · media (gravação/backing/  │
│                   metrônomo)                                              │
│ dsp/chain.py      gera filter-chain do PipeWire (DSP nativo em C)         │
│ jbl/boombox.py    status somente leitura                                  │
│ presets/library   tons, bundles, setlists (JSON versionado)               │
│ tone/engine.py    AI Tone Studio (regras locais + LLM opcional)           │
│ automation/       timeline por timestamp (relógio local ou MPRIS)         │
└──────────────┬──────────────────────────┬────────────────────────────────┘
               │ SysEx (rawmidi)          │ processos PipeWire
          Cube Baby                 pw-loopback | pipewire -c fx.conf
                                     (ogs.monitor.capture → ogs.monitor.playback → sink)
```

## Decisões

- **CLI primeiro.** O painel só chama a CLI; tudo que a UI faz é scriptável e testável.
- **Somente biblioteca padrão** no backend. `numpy` é opcional (afinador).
- **Nenhum DSP em Python.** O monitoramento é `pw-loopback` ou um `filter-chain` gerado; Python só
  orquestra (supervisor com sinais: SIGHUP volume, SIGUSR1 pânico, SIGUSR2 troca de saída, SIGTERM parada com rampa;
  os pedidos da CLI vão em `$XDG_RUNTIME_DIR/omarchy-guitar-studio/monitor-cmd.json`, o arquivo de estado
  é escrito só pelo supervisor). `jbl/transport.py` decide USB-C/Bluetooth/Auto; `audio/latencylab.py`
  mede latência acústica; `audio/profiles.py` define os perfis.
- **Identificadores persistentes.** Só `node.name`; IDs numéricos são resolvidos na hora e nunca
  guardados.
- **Hardware separado de regra de negócio.** `protocol` não sabe de presets; `pedal` não sabe de
  UI; `variants` é dado puro (gera a documentação).
- **Simulador** (`cubebaby/mock.py`) implementa o mesmo protocolo para CI e para desenvolver a UI
  sem hardware (`OGS_MOCK_PEDAL=guitar` ou `config simulate_pedal guitar`, sempre rotulado).

## Arquivos do usuário

| Caminho | Conteúdo |
| --- | --- |
| `~/.config/omarchy-guitar-studio/config.json` | preferências (volume, teto, latência, rotas, FX, rótulos de TYPE) |
| `~/.local/share/omarchy-guitar-studio/` | `tones/`, `setlists/`, `backups/`, `ir/` |
| `~/.local/state/omarchy-guitar-studio/` | `guitar-studio.log`, `midi-history.jsonl`, `supervisor.log` |
| `$XDG_RUNTIME_DIR/omarchy-guitar-studio/` | estado do monitor, gravação, backing; `fx.conf` |
| `~/Music/GuitarStudio/` | gravações |

## CPU/GPU

Medido: cadeia com gate+drive+EQ+delay+reverb = **125 µs por ciclo de 256 amostras** (5,33 ms),
cerca de 2 % de um núcleo do i5. Nenhuma biblioteca usada aproveita GPU; a RTX 5060 não é necessária
e GPU não reduziria a latência (o gargalo é o quantum do grafo, não o cálculo). Neural Amp Modeler
via LV2 roda em CPU.
