# Changelog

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
