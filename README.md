# Omarchy Guitar Studio — *Cube Baby Unleashed*

Native Omarchy guitar studio with reverse-engineered MIDI pedal control, USB audio routing, tone
management, DSP effects and JBL integration.

![Studio view](assets/screenshots/studio.png)

Local-first, keyboard-first, no Electron, no telemetry, no cloud. A Quickshell/QML bar widget for
[Omarchy](https://omarchy.org) on top of a first-class CLI (`guitar-studio`), written in Python with
the standard library only. Real-time DSP runs inside PipeWire (C), never in a Python loop.

> **Status: v0.3.0.** Redesigned UI (Quick Panel in the bar + Studio window). The real Cube Baby Guitar
> (`0x4F06`) has been identified, read and backed up on the maintainer's machine; live edits are sent
> but the pedal's live memory reads back as zeros, so live values in the UI are **estimates** (saved
> preset + acknowledged edits). Audible verification of edits, footswitch capture and any acoustic JBL
> measurement are still **pending** — see the [test matrix](docs/MATRIZ-DE-TESTES.md). Nothing here is
> presented as working on hardware until it has been measured there.

## What it does

| Area | Feature |
| --- | --- |
| **Cube Baby** | Variant auto-detection by chip id (Guitar `0x4F06`, AC `0x4FCE`), read presets A/B/C, live (volatile) editing of every documented parameter, save with automatic backup, full backup of accessible memory, IR export/import (dry-run first, backup always), USB loopback flag, section bypass |
| **Safety** | Hard whitelist of addresses: the firmware region is unreachable from the code; unknown variants are read-only; persistent writes need `--yes` and take a backup first |
| **Monitoring** | Guitar → Cube Baby → USB → PipeWire → any sink (JBL USB, headphones, speakers). Starts **muted**, links only after mute, ramps volume, **20 % hard cap**, panic button, hotplug recovery that never falls back to another device |
| **Linux FX** | Noise gate, drive, EQ (cuts only), cabinet IR, delay, reverb — PipeWire builtin filter-chain, no extra packages. ~125 µs DSP per 5.3 ms cycle measured with all five on |
| **Tone Library** | Open versioned JSON (`ogs-tone/1`), search, favourites, tags, artist/song/genre, bundles for sharing, setlists |
| **AI Tone Studio** | Local rule engine (song profiles + keywords) → only real pedal parameters, preview before apply, undo, save. Optional LLM via any command (`OGS_TONE_LLM_CMD="claude -p"`), validated against the same schema |
| **Practice** | Chromatic tuner (EADGBE), level meter with clip hold, metronome, WAV/FLAC recording, backing tracks with independent capped volume, tone automation by timestamp (local clock or MPRIS) |
| **JBL Boombox 4** | Status (USB, firmware revision, Bluetooth, battery via BlueZ). **USB-C / Bluetooth / Auto** output switch without restarting: ramped, verified single route, automatic failover and return. Codec + LE Audio readiness diagnostics. Performance profiles (64/128/256/512 frames per stream) |
| **Latency Lab** | Acoustic latency with a microphone (Fifine): matched filter in one graph cycle, median/P95/jitter/xruns, nominal vs measured, JSON export, USB-C vs Bluetooth benchmark, **Optimize Bluetooth** (fastest *stable* codec × quantum). Opt-in, low-volume, aborts on device loss |
| **Omarchy** | **Quick Panel** in the bar (monitoring, volume, presets, USB-C/Bluetooth/Auto, PANIC) and a native **Studio** window with six views: Studio, Tone Library, Practice, JBL, Settings and Dev Tools. Follows the Omarchy theme or a purple *Studio* theme, full keyboard control with visible focus, IPC, demo mode for reviews |

| Quick Panel | Practice | JBL & Latency Lab | Tone Library |
| --- | --- | --- | --- |
| ![](assets/screenshots/quick-panel.png) | ![](assets/screenshots/practice.png) | ![](assets/screenshots/jbl-latency.png) | ![](assets/screenshots/tone-library.png) |

| Real state, Omarchy theme | Settings | Dev Tools | Error state |
| --- | --- | --- | --- |
| ![](assets/screenshots/studio-omarchy-real.png) | ![](assets/screenshots/settings.png) | ![](assets/screenshots/dev-tools.png) | ![](assets/screenshots/state-error.png) |

*All screenshots are real captures of the plugin running in Omarchy 4.5 (Quickshell 0.3.2). Images in the
purple Studio theme use **demo mode** (Settings → Demo mode): every screen carries a "DEMO DATA" badge and
the numbers are illustrative, not measurements. The Omarchy-theme captures show the real state at capture
time: real Cube Baby connected, JBL and Fifine not connected.*

> **Latency results:** the Latency Lab method was validated on the real PipeWire graph with a virtual
> microphone of known delay (error < 0.01 ms). **No acoustic measurement of the JBL has been published yet**;
> see [docs/LATENCIA-BLUETOOTH.md](docs/LATENCIA-BLUETOOTH.md).

## Install

```bash
git clone https://github.com/pa1loh/omarchy-guitar-studio
cd omarchy-guitar-studio
./scripts/install.sh            # plugin + CLI, enables the bar widget; idempotent
./scripts/install.sh --hyprland # optional key bindings
guitar-studio doctor
```

Requirements: Omarchy 4.x (Quickshell shell), PipeWire ≥ 1.4, Python ≥ 3.10. Optional:
`python-numpy` (tuner), `playerctl` (MPRIS automation), `bluez-utils` (JBL battery), LV2 plugins
for compressor/chorus/pitch/NAM. Uninstall with `./scripts/uninstall.sh` (`--purge` removes data).

## CLI

```text
guitar-studio doctor | devices | status | diagnose | logs
guitar-studio start [--output NODE] | stop | panic | volume 15 | latency 128 | route list|input|output
guitar-studio meter | tuner
guitar-studio pedal info | inspect | backup | backups | presets | get | set gain=5 tone=9
guitar-studio pedal save --yes | restore <backup> --yes | loopback on|off | bypass [off]
guitar-studio pedal ir list | export --dest DIR | import cab.wav --slot 3 [--yes]
guitar-studio pedal label-type 6 high-gain
guitar-studio midi monitor | history
guitar-studio preset list | select A | export [--file F] | import F
guitar-studio tone generate "Metallica - Enter Sandman" [--apply] [--save NAME] [--ai]
guitar-studio tone list | search Q | apply ID | undo | fav ID | export --file F | import F
guitar-studio setlist save NAME tone1 tone2 | automation run song.txt [--backing F] [--mpris]
guitar-studio fx list | on reverb | set delay time_ms=420 mix=0.3 | lv2
guitar-studio record start|stop|list | backing play F|stop|volume 10 | metronome start --bpm 90
guitar-studio jbl status | battery
guitar-studio jbl connect usb|bluetooth|auto        # switch output live (ramped, no duplicate routes)
guitar-studio jbl codecs                            # negotiated codecs + LE Audio readiness
guitar-studio jbl profile ultra|performance|balanced|hq
guitar-studio jbl latency [--measure --yes]         # nominal vs acoustic latency (Fifine mic)
guitar-studio jbl benchmark --yes                   # USB-C vs Bluetooth
guitar-studio jbl optimize --yes                    # fastest stable Bluetooth codec x quantum
guitar-studio jbl restore-defaults
guitar-studio scene guitar-mode [--tone ID] [--start] [--open-panel]
```

Every command accepts `--json`. Keyboard in the panel: `space` start/stop, `←/→` volume, `a/b/c`
slot, `j/k` + `h/l` select and turn knobs, `t` tuner, `p` **panic**, `u` undo, `B` backup, `S S`
save, `1-4`/`Tab` tabs, `/` search, `g` generate.

## Safety

The JBL Boombox 4 this was built for has an intermittent fault related to volume changes, so the
defaults are conservative: nothing plays automatically, monitoring starts muted, all changes are
ramped (600 ms raised-cosine), the plugin's stream is capped at 20 % (raising it needs `--yes`), and
`panic` stops everything instantly. A software limit is **not** physical protection — use another
output for long sessions. Details: [docs/SEGURANCA.md](docs/SEGURANCA.md).

## Documentation (Português)

- [Protocolo do Cube Baby](docs/PROTOCOLO.md) · [Mapa de parâmetros](docs/MAPA-DE-PARAMETROS.md)
- [Relatório de engenharia reversa](docs/ENGENHARIA-REVERSA.md) · [Firmware: possibilidades reais](docs/FIRMWARE.md)
- [JBL Boombox 4](docs/JBL.md) · [USB-C × Bluetooth e latência](docs/LATENCIA-BLUETOOTH.md) · [Segurança](docs/SEGURANCA.md) · [Arquitetura](docs/ARQUITETURA.md)
- [Formatos abertos](docs/FORMATOS.md) · [Smart Home](docs/SMART-HOME.md) · [Matriz de testes](docs/MATRIZ-DE-TESTES.md)
- [Roadmap](docs/ROADMAP.md)

## Credits

Protocol knowledge comes from these projects (clean re-implementation, facts documented with
attribution): [pferreir/cuvave-midi](https://github.com/pferreir/cuvave-midi) (GPL-3.0),
[walbertfreitas/cubebaby-editor](https://github.com/walbertfreitas/cubebaby-editor) (MIT),
[MrGariZack/cubecontrol](https://github.com/MrGariZack/cubecontrol) (MIT),
[wkonda/CubeSuite](https://github.com/wkonda/CubeSuite) (GPL-3.0). JBL notes:
[NiceDayZc/openjbl](https://github.com/NiceDayZc/openjbl), [ffrafat/JBLControl](https://github.com/ffrafat/JBLControl),
[NeoHBz/JBLProtocol4](https://github.com/NeoHBz/JBLProtocol4), [T3lluz/omarchy-batteries](https://github.com/T3lluz/omarchy-batteries) (all MIT).

Not affiliated with Cuvave/M-VAVE, Harman/JBL or 37signals. Trademarks belong to their owners. No
vendor firmware, files or code are distributed.

## License

GPL-3.0-or-later — see [LICENSE](LICENSE).
