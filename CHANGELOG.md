# Changelog

## 0.3.0 — 2026-12-02

Product redesign and hardware findings.

- **New UI.** Quick Panel in the bar (input/output cards, A/B/C presets, big monitoring switch, volume knob,
  segmented meter, USB-C/Bluetooth/Auto switch, PANIC) and a native **Studio** window (Quickshell
  `FloatingWindow`) with six views: Studio (signal chain with circular knobs, effect LEDs, Linux FX, IR
  manager), Tone Library, Practice (tuner, recording, metronome, backing tracks; looper marked as not
  implemented), JBL (transport, battery, profiles, Latency Lab, codecs), Settings and Dev Tools.
- Design system in `qml/components/` (ThemeTokens, EffectKnob, EffectBlock, PresetCard, LevelMeter,
  TransportSwitch, StudioButton, StatusIndicator, DeviceCard, …). Follows the Omarchy theme or a purple
  *Studio* theme. Keyboard navigation with visible focus, tooltips, busy states.
- The panel confirms success only after the backend does (exit code + valid JSON + no `ok:false`), reverts
  optimistic values on failure, and binds debounced pedal writes to the slot they were made on.
- **Demo mode** (`ui-state --demo <scenario>` or Settings): labelled illustrative data for visual review;
  hardware commands are blocked while it is on.
- `preset rename`, `backing list`; `ui-state` now degrades per section (PipeWire down no longer blanks the panel).
- Hardware: the real Cube Baby's live RAM reads back as zeros (write-only); live state is now an estimate
  (saved preset + acknowledged edits). Read retries for dropped MIDI replies. `pedal save` refuses when
  there is nothing to save (previously it could have written zeros).
- PANIC cancels every running job (supervisor start, playback, Latency Lab, benchmark, Bluetooth optimize);
  a cancelled process never starts new playback; the Lab stops early on acoustic loss.
- CI: QML job (Node unit tests for the panel logic, qmltestrunner interaction tests, qmllint).

## 0.2.0 — 2026-12-02

JBL dual transport and latency engineering.

- `jbl connect usb|bluetooth|auto`: switch the monitoring output between USB-C and Bluetooth without
  restarting (ramp down → drop old links → link new → verify exactly one sink → ramp up). Auto prefers
  USB-C and falls back to Bluetooth; it fails over and returns automatically. The preference persists.
  The system default output is never changed.
- `jbl codecs`: codecs PipeWire can encode, codecs the JBL offered on this connection, active codec, and an
  LE Audio readiness check (controller CIS, BlueZ BAP/PACS, speaker LE Audio services). On the
  maintainer's machine LE Audio is blocked: BlueZ has no BAP endpoint and the JBL advertises no PACS/ASCS.
- Performance profiles `ultra` (64), `performance` (128), `balanced` (256), `hq` (512): per-stream quantum;
  a Bluetooth codec is only chosen among the ones the speaker offered, and "fastest" is measured, not assumed.
- Bluetooth Latency Lab (`jbl latency --measure --yes`, `jbl benchmark`, `jbl optimize`): acoustic latency
  measured with a microphone (Fifine) by matched filtering in a single graph cycle; mean/median/P95/jitter,
  xruns, codec, graph quantum, nominal vs acoustic, JSON export. Low-volume opt-in bursts, abort on
  device loss, incidents logged.
- `jbl restore-defaults`, `jbl results`, `jbl profile`; panic also stops the lab.
- New panel tab **JBL** (connection switch, profiles, Latency Lab, codecs/LE Audio).
- Supervisor requests now go through a command file (fixes a state-file race found while testing).
- 52 automated tests. The method was validated on the real PipeWire graph with virtual devices; **no
  acoustic measurement of the JBL exists yet** (speaker and Fifine were not connected).

## 0.1.0 — 2026-12-01

First public MVP.

- Cube Baby protocol re-implementation with variant detection (Guitar `0x4F06`, AC `0x4FCE`) and a hard address whitelist.
- CLI `guitar-studio` with JSON output: doctor, devices, status, diagnose, logs, pedal, preset, tone, setlist, automation, fx, record, backing, metronome, jbl, scene, meter, tuner.
- Safe live monitoring through PipeWire: muted start, ramps, 20 % cap, panic, hotplug recovery without fallback.
- Linux effects with PipeWire builtin filter-chain: gate, drive, EQ (cuts only), cab IR, delay, reverb.
- Tone library (`ogs-tone/1`), bundles, setlists, timestamp automation, local AI Tone Studio.
- Omarchy bar widget (Dashboard, Pedal Studio, Tone Library, Dev Tools), keyboard-first, theme-aware.
- Pedal simulator for CI; 33 automated tests.
- Not yet validated on the maintainer's physical Cube Baby / JBL (see docs/MATRIZ-DE-TESTES.md).
