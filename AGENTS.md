# AGENTS.md

Guidance for AI agents and contributors working on this repository.

- **Safety boundary is code, not UI.** Never widen the address whitelist in
  `backend/guitar_studio/cubebaby/pedal.py` without real-hardware evidence and a test. Never send an
  undocumented SysEx command or address to a pedal. No flashing, fuzzing or memory scanning.
- **Audio safety.** Monitoring must start muted, link after mute, ramp every change, respect
  `volume_cap`, and keep `node.dont-fallback`. Never change the system default sink. Never autoplay.
- **Honesty.** Do not label anything "confirmed" unless measured on hardware. Update
  `docs/MATRIZ-DE-TESTES.md` with what was actually run. No simulated control shown as real.
- **No new runtime dependencies** in the backend (stdlib; numpy optional). No DSP in Python loops.
- `variants.py` is the single source of truth for parameter maps; run `python3 scripts/gen-param-map.py`.
- Tests: `PYTHONPATH=backend python3 -m unittest discover -s tests -t .` (simulated pedal).
- Plugin check: `omarchy-plugin-validate .` — no symlinks inside the plugin folder.
- Never commit captures, serial numbers, MACs, tokens or vendor firmware.
- User docs in Portuguese (pt-BR) under `docs/`; README in English.
