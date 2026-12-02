"""guitar-studio - command line interface (first-class; the Omarchy panel is a client of it)."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import __version__, jobs, paths
from .audio import analysis, media, monitor
from .audio import pipewire as pw
from .cubebaby import ir as irmod
from .cubebaby import session
from .cubebaby.pedal import SLOTS, PedalError, slot_index
from .cubebaby.variants import BY_KEY
from .devices import usb
from .dsp import chain
from .audio import latencylab, profiles
from .jbl import bluetooth as jblbt
from .jbl import boombox
from .jbl import transport as jbltr
from .presets import library as lib
from .tone import engine

UNDO = paths.DATA / "undo-live.json"


class CliError(Exception):
    pass


# ----------------------------------------------------------------------------- output
def emit(args, data, human=None):
    if getattr(args, "json", False):
        print(json.dumps(data, indent=None if getattr(args, "compact", False) else 2, ensure_ascii=False, default=str))
        return
    if human:
        print(human(data) if callable(human) else human)
        return
    _pretty(data)


def _pretty(data, indent=0):
    pad = "  " * indent
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, (dict, list)) and v:
                print(f"{pad}{k}:")
                _pretty(v, indent + 1)
            else:
                print(f"{pad}{k}: {v}")
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, (dict, list)):
                print(f"{pad}-")
                _pretty(item, indent + 1)
            else:
                print(f"{pad}- {item}")
    else:
        print(f"{pad}{data}")


def cfg():
    return paths.load_config()


# ----------------------------------------------------------------------------- devices
def cmd_devices(a):
    devs = [d.to_dict() for d in usb.scan(only_known=not a.all)]
    out = {"usb": devs}
    if pw.available():
        try:
            objs = pw.dump()
            out["inputs"] = [n.to_dict() for n in pw.sources(objs)]
            out["outputs"] = [n.to_dict() for n in pw.sinks(objs)]
            out["default_output"] = pw.default_sink_name()
        except pw.PipeWireError as e:
            out["pipewire_error"] = str(e)
    emit(a, out)


def _pedal_summary() -> dict:
    loc = session.locate()
    if not loc["present"]:
        return {"connected": False}
    try:
        with session.open_pedal() as ped:
            info = ped.connect() if not ped.info else None
            res = {"connected": True, "mock": loc.get("mock", False), "variant": ped.variant.key if ped.variant else None,
                   "variant_name": ped.variant.name if ped.variant else f"unknown (chip 0x{ped.info.chip_id:04X})",
                   "chip_id": f"0x{ped.info.chip_id:04X}", "loopback": ped.loopback()}
            del info
            return res
    except PedalError as e:
        return {"connected": True, "error": str(e)}


def cmd_status(a):
    c = cfg()
    out = {"version": __version__, "pedal": _pedal_summary(), "monitor": monitor.status(),
           "jbl": boombox.status(), "record": media.record_status(), "backing": media.backing_status(),
           "slot": c.get("slot", "A"), "volume": c.get("volume"), "volume_cap": c.get("volume_cap"),
           "latency_requested": c.get("latency"),
           "fx": [k for k, v in chain.merged(c.get("fx", {})).items() if v["enabled"]]}
    emit(a, out)


def cmd_doctor(a):
    checks = []

    def check(name, ok, detail="", fix=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail, "fix": fix})

    check("python >= 3.10", sys.version_info >= (3, 10), sys.version.split()[0])
    try:
        import numpy  # noqa: F401
        check("numpy (tuner)", True, numpy.__version__)
    except ImportError:
        check("numpy (tuner)", False, "missing", "sudo pacman -S python-numpy")
    for tool in ("pw-dump", "pw-cli", "pw-link", "pw-loopback", "pw-record", "pw-play", "pw-top", "pipewire"):
        check(tool, shutil.which(tool), shutil.which(tool) or "missing", "sudo pacman -S pipewire")
    check("playerctl (MPRIS, optional)", shutil.which("playerctl"), "", "sudo pacman -S playerctl")
    check("bluetoothctl (JBL battery, optional)", shutil.which("bluetoothctl"), "", "sudo pacman -S bluez-utils")
    loc = session.locate()
    check("Cube Baby on USB", loc["present"], "301a:5555" if loc["present"] else "not connected",
          "plug the pedal into a USB port (data cable)")
    if loc["present"] and not loc.get("mock"):
        node = loc.get("rawmidi")
        check("Cube Baby rawmidi node", node, node or "none", "sudo modprobe snd-usb-audio")
        if node:
            check("rawmidi access", os.access(node, os.R_OK | os.W_OK), node,
                  "log in at the seat (uaccess) or add your user to the 'audio' group")
    jbl = usb.find("jbl-boombox4")
    check("JBL Boombox 4 on USB (optional)", jbl, jbl.id if jbl else "not connected",
          "connect USB-C and switch the speaker to USB audio mode")
    if pw.available():
        try:
            objs = pw.dump()
            check("Cube Baby audio input in PipeWire", pw.auto_input(objs), (pw.auto_input(objs) or pw.Node(0, "", "", "", None, None, {}, None)).name)
            check("JBL sink in PipeWire (optional)", pw.auto_output(objs), (pw.auto_output(objs) or pw.Node(0, "", "", "", None, None, {}, None)).name)
        except pw.PipeWireError as e:
            check("PipeWire reachable", False, str(e), "systemctl --user restart pipewire wireplumber")
    plugin = Path.home() / ".config/omarchy/plugins/pa1loh.guitar-studio/manifest.json"
    check("Omarchy plugin installed", plugin.exists(), str(plugin.parent), "./scripts/install.sh")
    lv2 = chain.lv2_status()
    check("LV2 extras (optional: compressor/chorus/pitch/NAM)", any(lv2["capabilities"].values()),
          json.dumps({k: len(v) for k, v in lv2["capabilities"].items()}),
          "optional: sudo pacman -S x42-plugins lsp-plugins-lv2 guitarix")
    ok = all(c["ok"] for c in checks if "optional" not in c["check"])
    emit(a, {"ok": ok, "checks": checks}, None if a.json else lambda d: "\n".join(
        f"{'✓' if c['ok'] else '✗'} {c['check']}: {c['detail']}" + (f"\n    → {c['fix']}" if not c['ok'] and c['fix'] else "")
        for c in d["checks"]))
    return 0 if ok else 1


_SERIAL = __import__("re").compile(r"(?<=[_-])[0-9A-Fa-f]{8,}(?=[-_.]|$)")


def redact(obj):
    """Remove serial-number-like tokens (PipeWire/ALSA names embed them) from shareable reports."""
    if isinstance(obj, dict):
        return {k: redact(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, str):
        return pw.redact_name(_SERIAL.sub("SERIAL", obj))
    return obj


def cmd_diagnose(a):
    out = {"version": __version__, "kernel": os.uname().release, "python": sys.version.split()[0]}
    out["usb"] = [d.to_dict() for d in usb.scan(only_known=True)]
    if pw.available():
        try:
            out["pipewire_settings"] = {k: v for k, v in pw.graph_settings().items() if k.startswith("clock.")}
            objs = pw.dump()
            out["inputs"] = [n.to_dict() for n in pw.sources(objs)]
            out["outputs"] = [n.to_dict() for n in pw.sinks(objs)]
            out["our_nodes"] = [n.to_dict() for n in pw.nodes(objs) if n.name.startswith("ogs.")]
        except pw.PipeWireError as e:
            out["pipewire_error"] = str(e)
    out["monitor"] = monitor.status()
    out["pedal"] = _pedal_summary()
    out["jbl"] = boombox.status()
    out["lv2"] = chain.lv2_status()
    out["config"] = cfg()
    emit(a, redact(out))


def cmd_logs(a):
    if not paths.LOG.exists():
        emit(a, [], "no log yet")
        return
    lines = paths.LOG.read_text().splitlines()[-a.n:]
    if a.json:
        emit(a, [json.loads(x) for x in lines if x.startswith("{")])
    else:
        print("\n".join(lines))


# ----------------------------------------------------------------------------- monitoring
def cmd_start(a):
    st = monitor.start(cfg(), a.input, a.output, a.volume, a.latency)
    emit(a, st)


def cmd_stop(a):
    emit(a, monitor.stop(panic=False))


def cmd_panic(a):
    # 1. cancel epoch + SIGTERM to lab/benchmark/optimizer jobs: none of them may start a new sound
    stopped = jobs.cancel_all("panic")
    # 2. monitoring supervisor (mute first, then tear down)
    res = monitor.stop(panic=True)
    # 3. any test stream still alive (safety net if a job was killed before its cleanup ran)
    subprocess.run(["pkill", "-f", "node.name=ogs.lab."], capture_output=True)
    media.backing_stop()
    media.metronome_stop()
    paths.log("panic", jobs=[j["kind"] for j in stopped])
    emit(a, {**res, "jobs_cancelled": stopped, "backing": "stopped", "metronome": "stopped"})


def cmd_volume(a):
    c = cfg()
    if a.percent is None:
        emit(a, {"volume": c["volume"], "cap": c["volume_cap"]})
        return
    vol = monitor.capped(a.percent, c)
    c["volume"] = vol
    paths.save_config(c)
    res = monitor.set_volume(c, vol)
    if a.percent > vol:
        res["note"] = f"capped at {c['volume_cap']}% (safe mode). Raise deliberately with: guitar-studio config volume_cap <n>"
    emit(a, res)


def cmd_latency(a):
    c = cfg()
    if a.frames:
        if a.frames not in (64, 128, 256, 512, 1024):
            raise CliError("latency must be one of 64, 128, 256, 512, 1024 frames")
        c["latency"] = a.frames
        paths.save_config(c)
    st = monitor.status()
    emit(a, {"requested_frames": c["latency"], "requested_ms": round(c["latency"] / 48, 2),
             "measured": st.get("measured_latency") if st.get("running") else None,
             "note": "applies on next start" if st.get("running") and a.frames else ""})


def cmd_route(a):
    c = cfg()
    if a.action == "list":
        objs = pw.dump()
        emit(a, {"input": c.get("input") or "auto (Cube Baby)", "output": c.get("output") or "auto (JBL USB, else default sink)",
                 "inputs": [n.to_dict() for n in pw.sources(objs)], "outputs": [n.to_dict() for n in pw.sinks(objs)]})
        return
    key = "input" if a.action == "input" else "output"
    if a.name in (None, "auto"):
        c[key] = None
    else:
        if not pw.find(a.name):
            raise CliError(f"no PipeWire node named {a.name!r} (see: guitar-studio route list)")
        c[key] = a.name
    paths.save_config(c)
    emit(a, {key: c[key] or "auto", "note": "applies on next start"})


def cmd_meter(a):
    c = cfg()
    src = a.input or c.get("input") or (pw.auto_input().name if pw.auto_input() else None)
    if not src:
        raise CliError("no guitar input found")
    return analysis.stream(src, "meter", a.seconds)


def cmd_tuner(a):
    c = cfg()
    src = a.input or c.get("input") or (pw.auto_input().name if pw.auto_input() else None)
    if not src:
        raise CliError("no guitar input found")
    return analysis.stream(src, "tuner", a.seconds, 0.1)


# ----------------------------------------------------------------------------- pedal
def cmd_pedal(a):
    act = a.action
    if act == "label-type":
        c = cfg()
        if not 0 <= a.value <= 8:
            raise CliError("TYPE is 0-8")
        c.setdefault("amp_type_labels", {})[str(a.value)] = a.label
        paths.save_config(c)
        emit(a, {"amp_type_labels": c["amp_type_labels"]})
        return
    if act == "params":
        emit(a, {k: v.to_dict() for k, v in BY_KEY.items()})
        return
    if act == "backups":
        emit(a, session.list_backups())
        return
    with session.open_pedal() as ped:
        if act == "info":
            loc = session.locate()
            out = {"identify": ped.identify(), "flash_info": ped.info.to_dict(),
                   "variant": ped.variant.to_dict() if ped.variant else None,
                   "block_size": ped.block, "status_raw": ped.status().hex(" "),
                   "loopback": ped.loopback(), "usb": loc.get("usb"), "rawmidi": loc.get("rawmidi")}
            emit(a, out)
        elif act == "inspect":
            out = {"flash_info": ped.info.to_dict(), "status_raw": ped.status().hex(" "),
                   "presets_persistent_raw": ped.read_presets(False).hex(" "),
                   "live_ram_raw": ped.read_live_ram().hex(" "), "loopback": ped.loopback(),
                   "live_ram_note": "the live region is write-only on the real pedal (reads return zeros)"}
            if ped.variant:
                out["presets_persistent"] = ped.presets(False)
                out["presets_live_estimated"] = out["presets_live"] = ped.presets(True)
                out["live_differs_from_saved"] = [s for s in SLOTS if out["presets_live"][s] != out["presets_persistent"][s]]
            irs = []
            for i in range(8):
                rec = irmod.parse_record(ped.read_ir_slot(i))
                rec.pop("samples", None)
                irs.append({"slot": i, **rec})
            out["ir_slots"] = irs
            emit(a, out)
        elif act == "backup":
            d = session.backup(ped, include_irs=not a.no_irs, label=a.label or "manual")
            emit(a, {"backup": str(d), "files": sorted(p.name for p in d.iterdir())})
        elif act == "presets":
            emit(a, ped.presets(live=not a.saved))
        elif act == "get":
            slot = a.slot or cfg().get("slot", "A")
            emit(a, {"slot": slot, "params": ped.presets(live=True)[slot.upper()]})
        elif act == "set":
            slot = a.slot or cfg().get("slot", "A")
            results = {}
            for kv in a.pairs:
                if "=" not in kv:
                    raise CliError(f"expected key=value, got {kv!r}")
                k, v = kv.split("=", 1)
                results[k] = ped.set_live(slot, k, v)
            paths.log("pedal.set_live", slot=slot, values=results)
            emit(a, {"slot": slot, "applied_live": results, "persisted": False})
        elif act == "save":
            if not a.yes:
                raise CliError("saving writes the pedal's persistent preset memory. A backup is taken first. Re-run with --yes")
            live, saved = ped.read_presets(live=True), ped.read_presets(live=False)
            if live == saved:
                raise CliError("nothing to save: no live edits were sent by Guitar Studio since the pedal was plugged in "
                               "(the pedal's live RAM cannot be read, so changes made on the pedal itself are not known)")
            b = session.backup(ped, include_irs=False, label="before-save")
            ped.save_presets(live, confirmed=True)
            paths.log("pedal.save", backup=str(b))
            emit(a, {"saved": True, "backup": str(b), "source": "saved presets + edits sent by Guitar Studio"})
        elif act == "restore":
            if not a.yes:
                raise CliError("restore overwrites the pedal's saved presets with the backup. Re-run with --yes")
            raw = session.load_backup_presets(a.path)
            b = session.backup(ped, include_irs=False, label="before-restore")
            ped.save_presets(raw, confirmed=True)
            emit(a, {"restored": a.path, "backup_of_previous": str(b)})
        elif act == "bypass":
            slot = (a.slot or cfg().get("slot", "A")).upper()
            switches = [p.key for p in ped.variant.params if p.kind == "switch"] if ped.variant else []
            if not switches:
                raise CliError("unknown variant: bypass unavailable")
            if a.state == "off":
                if not UNDO.exists():
                    raise CliError("no stored state to restore")
                u = json.loads(UNDO.read_text())
                for k in switches:
                    ped.set_live(u["slot"], k, u["params"][k])
                UNDO.unlink()
                emit(a, {"bypass": False, "slot": u["slot"]})
            else:
                applied = _apply_live(ped, slot, {k: 0 for k in switches})
                emit(a, {"bypass": True, "slot": slot, "switched_off": switches, "applied": applied,
                         "note": "All pedal sections off (volatile). This approximates a DI signal; whether the "
                                 "USB path is truly unprocessed is not verified. Restore: guitar-studio pedal bypass off"})
        elif act == "loopback":
            if a.state is None:
                emit(a, {"loopback": ped.loopback()})
            else:
                ped.set_loopback(a.state == "on")
                emit(a, {"loopback": ped.loopback()})
        elif act == "ir":
            _pedal_ir(a, ped)


def _pedal_ir(a, ped):
    if a.ir_action == "list":
        out = []
        for i in range(8):
            rec = irmod.parse_record(ped.read_ir_slot(i))
            rec.pop("samples", None)
            out.append({"slot": i, **rec})
        emit(a, out)
    elif a.ir_action == "export":
        dest = Path(a.dest or ".").expanduser()
        dest.mkdir(parents=True, exist_ok=True)
        files = []
        for i in ([a.slot] if a.slot is not None else range(8)):
            sec = ped.read_ir_slot(i)
            rec = irmod.parse_record(sec)
            if rec["empty"] or not rec.get("valid"):
                continue
            f = dest / f"cubebaby-ir-{i}.wav"
            irmod.record_to_wav(sec, f)
            files.append(str(f))
        emit(a, {"exported": files})
    elif a.ir_action == "import":
        if a.slot is None:
            raise CliError("--slot is required")
        a.file = str(Path(a.file).expanduser())
        record, info = irmod.wav_to_record(a.file, distance=a.distance)
        if not a.yes:
            emit(a, {"dry_run": True, "slot": a.slot, **info,
                     "note": "nothing written. Re-run with --yes to back up all IRs and write this slot"})
            return
        b = session.backup(ped, include_irs=True, label=f"before-ir-{a.slot}")
        ped.write_ir_slot(a.slot, record, confirmed=True)
        paths.log("pedal.ir_import", slot=a.slot, file=a.file, backup=str(b))
        emit(a, {"written": True, "slot": a.slot, "backup": str(b), **info})


# ----------------------------------------------------------------------------- midi
def cmd_midi(a):
    if a.action == "history":
        if not paths.HISTORY.exists():
            emit(a, [])
            return
        lines = paths.HISTORY.read_text().splitlines()[-a.n:]
        emit(a, [json.loads(x) for x in lines])
        return
    loc = session.locate()
    if not loc["present"] or not loc.get("rawmidi") or loc.get("mock"):
        raise CliError("Cube Baby rawmidi port not available")
    from .cubebaby import protocol as p
    from .midi.rawmidi import RawMidi
    print(f"# passive MIDI monitor on {loc['rawmidi']} (read-only). Ctrl+C to stop.", file=sys.stderr)
    t0 = time.monotonic()
    with RawMidi(loc["rawmidi"]) as m:
        try:
            while True:
                msg = m.receive(1.0)
                if msg is None:
                    continue
                rec = {"t": round(time.monotonic() - t0, 3), "raw": msg.hex(" ")}
                if msg[0] == 0xF0:
                    try:
                        rec["sysex"] = p.decode(msg).describe()
                    except p.ProtocolError as e:
                        rec["sysex_error"] = str(e)
                else:
                    st = msg[0] & 0xF0
                    rec["type"] = {0x80: "note_off", 0x90: "note_on", 0xB0: "cc", 0xC0: "program", 0xE0: "pitch"}.get(st, hex(st))
                    rec["channel"] = (msg[0] & 0x0F) + 1
                print(json.dumps(rec), flush=True)
        except KeyboardInterrupt:
            return 0


# ----------------------------------------------------------------------------- presets / tones
def _apply_live(ped, slot: str, values: dict, keep_volume: bool = True) -> dict:
    before = ped.presets(live=True)[slot]
    paths.ensure(paths.DATA)
    UNDO.write_text(json.dumps({"slot": slot, "variant": ped.variant.key, "params": before, "ts": time.time()}))
    applied = {}
    for k, v in values.items():
        if keep_volume and k == "volume":
            continue
        try:
            ped.variant.param(k)
        except KeyError:
            continue
        if before.get(k) != v:
            applied[k] = ped.set_live(slot, k, v)
    return applied


def cmd_preset(a):
    c = cfg()
    if a.action == "select":
        s = a.slot.upper()
        slot_index(s)
        c["slot"] = s
        paths.save_config(c)
        emit(a, {"edit_slot": s, "note": "Selects the slot that live edits and tones target. Switching the pedal's "
                                         "active preset over USB is not documented; use the pedal's switch."})
        return
    if a.action == "rename":
        s_ = (a.slot or "").upper()
        slot_index(s_)
        names = dict(c.get("slot_names") or {})
        names[s_] = (a.name or "").strip()[:32]
        c["slot_names"] = names
        paths.save_config(c)
        emit(a, {"slot_names": names, "note": "names are stored by Guitar Studio; the pedal has no preset names"})
        return
    if a.action == "list":
        with session.open_pedal() as ped:
            live, saved = ped.presets(live=True), ped.presets(live=False)
        emit(a, {"edit_slot": c.get("slot", "A"), "variant": ped.variant.key,
                 "slots": {s: {"live": live[s], "saved": saved[s], "modified": live[s] != saved[s]} for s in SLOTS}})
        return
    if a.action == "export":
        with session.open_pedal() as ped:
            live = ped.presets(live=True)
            variant = ped.variant.key
        slots = [a.slot.upper()] if a.slot else list(SLOTS)
        saved = []
        for s in slots:
            t = lib.new_tone(f"{a.name or 'pedal'} {s}", live[s], variant, source="pedal", tags=["from-pedal"])
            saved.append(lib.save(t)["id"])
        if a.file:
            lib.export_bundle(saved, a.file)
        emit(a, {"saved_tones": saved, "file": a.file})
        return
    if a.action == "import":
        emit(a, lib.import_file(a.file, overwrite=a.overwrite))


def cmd_tone(a):
    c = cfg()
    act = a.action
    if act == "generate":
        variant = a.variant
        if not variant:
            loc = session.locate()
            variant = "guitar"
            if loc["present"]:
                try:
                    with session.open_pedal() as ped:
                        variant = ped.variant.key if ped.variant else "guitar"
                except PedalError:
                    pass
        res = engine.generate(a.text, variant, c.get("amp_type_labels"), use_llm=a.ai)
        if a.save:
            meta = {}
            if res["matched"] and res["matched"][0]["type"] == "song":
                meta = {"artist": res["matched"][0]["artist"].title(), "song": res["matched"][0]["song"].title()}
            t = lib.new_tone(a.save, res["pedal"], variant, linux_fx=res["linux_fx"], source="generated",
                             notes="; ".join(res["notes"]), tags=["generated"], **meta)
            res["saved"] = lib.save(t)["id"]
        if a.apply:
            with session.open_pedal() as ped:
                slot = c.get("slot", "A")
                res["applied"] = _apply_live(ped, slot, res["pedal"], keep_volume=not a.with_volume)
                res["slot"] = slot
        emit(a, res)
    elif act == "apply":
        t = lib.load(a.id)
        with session.open_pedal() as ped:
            if ped.variant.key != t["variant"]:
                raise CliError(f"tone is for '{t['variant']}' but the pedal is '{ped.variant.key}'")
            slot = (a.slot or c.get("slot", "A")).upper()
            applied = _apply_live(ped, slot, t["pedal"], keep_volume=not a.with_volume)
        paths.log("tone.apply", tone=t["id"], slot=slot)
        emit(a, {"tone": t["id"], "slot": slot, "applied_live": applied, "persisted": False,
                 "undo": "guitar-studio tone undo"})
    elif act == "undo":
        if not UNDO.exists():
            raise CliError("nothing to undo")
        u = json.loads(UNDO.read_text())
        with session.open_pedal() as ped:
            for k, v in u["params"].items():
                ped.set_live(u["slot"], k, v)
        UNDO.unlink()
        emit(a, {"restored_slot": u["slot"], "params": u["params"]})
    elif act in ("list", "search"):
        res = lib.search(a.query or "", tag=a.tag, favorites=a.favorites, artist=a.artist, genre=a.genre)
        emit(a, res, None if a.json else lambda r: "\n".join(
            f"{'★' if t['favorite'] else ' '} {t['id']:<32} {t['artist'] or '-':<18} {t['song'] or t['name']}  [{', '.join(t['tags'])}]"
            for t in r) or "no tones")
    elif act == "show":
        emit(a, lib.load(a.id))
    elif act == "save":
        with session.open_pedal() as ped:
            slot = (a.slot or c.get("slot", "A")).upper()
            params = ped.presets(live=True)[slot]
            t = lib.new_tone(a.name, params, ped.variant.key, artist=a.artist or "", song=a.song or "",
                             genre=a.genre or "", tags=a.tags.split(",") if a.tags else [], source="pedal")
        emit(a, lib.save(t))
    elif act == "fav":
        emit(a, lib.set_favorite(a.id, not a.off))
    elif act == "delete":
        emit(a, {"deleted": lib.delete(a.id)})
    elif act == "export":
        emit(a, lib.export_bundle(a.ids or None, a.file))
    elif act == "import":
        emit(a, lib.import_file(a.file, overwrite=a.overwrite))


def cmd_setlist(a):
    if a.action == "list":
        emit(a, lib.setlists())
    elif a.action == "show":
        emit(a, lib.setlist_load(a.name))
    elif a.action == "save":
        items = [{"tone": t} for t in a.tones]
        emit(a, lib.setlist_save(a.name, items))


def cmd_automation(a):
    from .automation import timeline
    cues = timeline.parse(Path(a.file).read_text())
    if a.action == "check":
        for cu in cues:
            if cu.target.startswith("tone:"):
                lib.load(cu.target[5:])
        emit(a, [c.to_dict() for c in cues])
        return
    c = cfg()
    if a.backing:
        media.backing_play(c, a.backing)

    def apply(cue):
        with session.open_pedal() as ped:
            if cue.target in SLOTS:
                saved = ped.presets(live=False)[cue.target]
                slot = c.get("slot", "A")
                _apply_live(ped, slot, saved)
            else:
                t = lib.load(cue.target[5:])
                _apply_live(ped, c.get("slot", "A"), t["pedal"])
    timeline.run(cues, apply, clock="mpris" if a.mpris else "local", player=a.player,
                 on_event=lambda e: print(json.dumps(e), flush=True))


# ----------------------------------------------------------------------------- fx
def cmd_fx(a):
    c = cfg()
    fx = c.setdefault("fx", {})
    if a.action == "list":
        emit(a, {"chain": chain.merged(fx), "lv2": chain.lv2_status(),
                 "note": "changes apply on the next `guitar-studio start`"})
        return
    if a.action == "lv2":
        emit(a, chain.lv2_status())
        return
    if a.effect not in chain.FX_KEYS:
        raise CliError(f"effect must be one of {', '.join(chain.FX_KEYS)}")
    e = fx.setdefault(a.effect, {})
    if a.action in ("on", "off"):
        e["enabled"] = a.action == "on"
    elif a.action == "set":
        for kv in a.pairs:
            k, v = kv.split("=", 1)
            if k not in chain.DEFAULTS[a.effect]:
                raise CliError(f"{a.effect} has no setting {k!r}")
            e[k] = v if k == "ir" else float(v)
        if a.effect == "cab" and e.get("ir"):
            e["ir"] = str(Path(e["ir"]).expanduser().resolve())
    paths.save_config(c)
    emit(a, {a.effect: chain.merged(fx)[a.effect], "note": "applies on the next start"})


# ----------------------------------------------------------------------------- media
def cmd_record(a):
    if a.action == "start":
        emit(a, media.record_start(cfg(), a.format, a.input, a.name))
    elif a.action == "stop":
        emit(a, media.record_stop())
    elif a.action == "status":
        emit(a, media.record_status())
    elif a.action == "list":
        emit(a, media.recordings())


def cmd_backing(a):
    c = cfg()
    if a.action == "play":
        emit(a, media.backing_play(c, str(Path(a.file).expanduser()), a.volume, a.output))
    elif a.action == "stop":
        emit(a, media.backing_stop())
    elif a.action == "volume":
        c["backing_volume"] = min(a.percent, c.get("backing_cap", 20))
        paths.save_config(c)
        emit(a, media.backing_volume(c, a.percent))
    elif a.action == "status":
        emit(a, media.backing_status())
    elif a.action == "list":
        emit(a, media.backing_list())


def cmd_metronome(a):
    if a.action == "start":
        emit(a, media.metronome_start(cfg(), a.bpm, a.beats, a.volume))
    else:
        emit(a, media.metronome_stop())


# ----------------------------------------------------------------------------- jbl
def _lab_mic(a):
    if a.mic:
        if not pw.find(a.mic):
            raise CliError(f"no PipeWire source named {a.mic!r} (see: guitar-studio route list)")
        return a.mic
    m = latencylab.find_mic()
    if not m:
        raise CliError("Fifine microphone not found: connect it or pass --mic <node.name>")
    return m.name


def _lab_sink(a, c):
    want = a.target or c.get("jbl_transport", "auto")
    transport, node = jbltr.choose(want, c)
    if not node:
        raise CliError(f"no JBL output for '{want}' right now (see: guitar-studio jbl status)")
    return node


def cmd_jbl(a):
    c = cfg()
    act = a.action
    if act == "battery":
        return emit(a, boombox.battery())
    if act == "status":
        return emit(a, {**boombox.status(), "transport": jbltr.status(c)})
    if act == "connect":
        if a.arg not in jbltr.MODES:
            raise CliError("jbl connect usb|bluetooth|auto")
        return emit(a, jbltr.connect(a.arg, c, bt_connect_if_needed=not a.no_bt_connect))
    if act == "codecs":
        if a.arg:  # explicit codec choice among the ones the speaker offered
            return emit(a, jblbt.set_codec(a.arg))
        out = jblbt.codecs()
        out["le_audio"] = jblbt.le_audio_readiness()
        return emit(a, out)
    if act == "profile":
        if not a.arg:
            return emit(a, {"active": c.get("perf_profile", "balanced"),
                            "profiles": [profiles.describe(k) for k in profiles.PROFILES]})
        key = profiles.resolve(a.arg)
        res = {"applied": profiles.apply(key, c)}
        try:
            info = jblbt.codecs()
        except pw.PipeWireError:
            info = {"offered_by_speaker": [], "active": None}
        offered = [o["codec"] for o in info["offered_by_speaker"]]
        want = profiles.bt_codec_for(key, c, offered)
        if want and info.get("active") and want != info["active"]:
            res["codec"] = jblbt.set_codec(want)
        elif profiles.PROFILES[key]["bt_codec"] == "measured" and not c.get("bt_optimized"):
            res["codec_note"] = "codec unchanged: run `guitar-studio jbl optimize --yes` to measure the fastest one"
        st = monitor.read_state()
        if st and a.restart:
            monitor.stop()
            res["monitor"] = monitor.start(cfg())
        elif st:
            res["monitor"] = "running with the old quantum; applies on next start (or pass --restart)"
        return emit(a, res)
    if act == "latency":
        if not a.measure:
            out = {"profile": profiles.describe(c.get("perf_profile", "balanced")),
                   "monitor": monitor.status().get("measured_latency"),
                   "bt_optimized": c.get("bt_optimized"), "recent_measurements": latencylab.results(10),
                   "note": "nominal = PipeWire quantum; acoustic = Latency Lab (jbl latency --measure --yes)"}
            return emit(a, out)
        node = _lab_sink(a, c)
        with jobs.job("latency-lab") as j:
            r = latencylab.measure(node.name, _lab_mic(a), confirmed=a.yes, bursts=a.bursts,
                                   volume=a.volume or min(12, c["volume_cap"]), quantum=a.quantum or c["latency"],
                                   cfg=c, job=j)
        r["verdict"] = latencylab.verdict((r.get("latency_ms") or {}).get("median"))
        return emit(a, r)
    if act == "benchmark":
        with jobs.job("benchmark") as j:
            return emit(a, latencylab.benchmark(_lab_mic(a), confirmed=a.yes, cfg=c, bursts=a.bursts,
                                                volume=a.volume or min(12, c["volume_cap"]), quantum=a.quantum,
                                                job=j))
    if act == "optimize":
        prog = None if a.json else (lambda m: print(f"  testing {m} ...", file=sys.stderr))
        with jobs.job("bt-optimize") as j:
            return emit(a, latencylab.optimize(_lab_mic(a), confirmed=a.yes, cfg=c, bursts=min(a.bursts, 8),
                                               volume=a.volume or min(12, c["volume_cap"]), progress=prog, job=j))
    if act == "results":
        return emit(a, latencylab.results(50))
    if act == "restore-defaults":
        res = {"codec": jblbt.restore_codec()}
        for k in ("jbl_transport", "jbl_auto_bluetooth", "perf_profile", "latency", "bt_optimized"):
            c[k] = paths.DEFAULTS[k]
        paths.save_config(c)
        res["config"] = {k: c[k] for k in ("jbl_transport", "jbl_auto_bluetooth", "perf_profile", "latency")}
        res["note"] = "measurement files in ~/.local/share/omarchy-guitar-studio/latency are kept"
        paths.log("jbl.restore-defaults")
        return emit(a, res)
    raise CliError(f"unknown jbl action {act}")


# ----------------------------------------------------------------------------- config / scene / ui
def cmd_config(a):
    c = cfg()
    if a.key is None:
        emit(a, c)
        return
    if a.value is None:
        emit(a, {a.key: c.get(a.key)})
        return
    if a.key not in paths.DEFAULTS:
        raise CliError(f"unknown key {a.key!r}")
    try:
        val = json.loads(a.value)
    except ValueError:
        val = a.value
    if a.key == "volume_cap" and float(val) > 20 and not a.yes:
        raise CliError("raising the volume cap above 20% leaves JBL safe mode. Re-run with --yes if you really mean it")
    c[a.key] = val
    paths.save_config(c)
    emit(a, {a.key: val})


def cmd_scene(a):
    """Guitar Mode: detect devices, pick tone, prepare routing, open the panel. Never plays sound unless --start."""
    steps = []
    loc = session.locate()
    steps.append({"step": "pedal", "ok": loc["present"]})
    jbl = boombox.status()
    steps.append({"step": "output", "ok": True, "jbl": jbl["mode"]})
    if a.tone and loc["present"]:
        try:
            with session.open_pedal() as ped:
                t = lib.load(a.tone)
                _apply_live(ped, cfg().get("slot", "A"), t["pedal"])
            steps.append({"step": "tone", "ok": True, "tone": a.tone})
        except (PedalError, FileNotFoundError) as e:
            steps.append({"step": "tone", "ok": False, "error": str(e)})
    if a.start:
        try:
            monitor.start(cfg())
            steps.append({"step": "monitor", "ok": True, "volume": cfg()["volume"]})
        except monitor.MonitorError as e:
            steps.append({"step": "monitor", "ok": False, "error": str(e)})
    else:
        steps.append({"step": "monitor", "ok": True, "note": "not started (opt-in: --start)"})
    if a.open_panel and shutil.which("omarchy-shell"):
        subprocess.run(["omarchy-shell", "pa1loh.guitar-studio", "open"], capture_output=True)
        steps.append({"step": "panel", "ok": True})
    _mqtt_publish({"scene": "guitar-mode", "steps": steps})
    emit(a, {"scene": "guitar-mode", "steps": steps})


def _mqtt_publish(payload: dict):
    c = cfg().get("mqtt", {})
    if not c.get("enabled") or not shutil.which("mosquitto_pub"):
        return
    subprocess.run(["mosquitto_pub", "-h", c.get("host", "localhost"), "-t", c.get("topic", "omarchy/guitar-studio"),
                    "-m", json.dumps(payload)], capture_output=True, timeout=5)


def cmd_ui_state(a):
    """Single JSON snapshot for the Omarchy panel."""
    c = cfg()
    scenario = a.demo or c.get("demo_mode")
    if scenario:
        from . import demo
        a.json = True
        a.compact = True
        return emit(a, demo.snapshot(scenario, c, __version__))
    out = {"version": __version__, "demo": None,
           "config": {k: c.get(k) for k in ("volume", "volume_cap", "latency", "slot", "input", "output",
                                            "backing_volume", "backing_cap", "amp_type_labels", "slot_names",
                                            "ui_theme", "demo_mode", "simulate_pedal", "jbl_auto_bluetooth")},
           "profile": c.get("perf_profile", "balanced"), "bt_optimized": c.get("bt_optimized"),
           "fx": chain.merged(c.get("fx", {})), "errors": {}}

    # Each section degrades on its own: one unavailable service (PipeWire down, BlueZ missing)
    # must not blank the whole panel. The error is reported per section for the UI.
    def section(key, fn, fallback=None):
        try:
            out[key] = fn()
        except Exception as e:  # noqa: BLE001 - reported to the UI, never swallowed silently
            out[key] = fallback
            out["errors"][key] = str(e) or type(e).__name__

    section("metronome", media.metronome_status, {"running": False})
    section("recordings", lambda: media.recordings()[:5], [])
    section("jobs", jobs.running, [])
    section("monitor", monitor.status, {"running": False})
    section("jbl", boombox.status, None)
    section("record", media.record_status, {"running": False})
    section("transport", lambda: jbltr.status(c), None)
    section("latency_results", lambda: latencylab.results(4), [])
    section("lab_mic", lambda: (lambda m: m.description if m else None)(latencylab.find_mic()), None)
    section("backing", media.backing_status, {"running": False})
    loc = session.locate()
    out["pedal"] = {"connected": loc["present"], "mock": loc.get("mock", False)}
    if loc["present"] and a.pedal:
        try:
            with session.open_pedal() as ped:
                out["pedal"].update({"variant": ped.variant.to_dict() if ped.variant else None,
                                     "chip_id": f"0x{ped.info.chip_id:04X}", "loopback": ped.loopback()})
                if ped.variant:
                    live, saved = ped.presets(True), ped.presets(False)
                    out["pedal"]["live"] = live
                    out["pedal"]["saved"] = saved
                    out["pedal"]["live_source"] = "estimated"
                    out["pedal"]["modified"] = [s for s in SLOTS if live[s] != saved[s]]
                    out["pedal"]["read_retries"] = ped.retries
        except PedalError as e:
            out["pedal"]["error"] = str(e)
    try:
        objs = pw.dump()
        out["inputs"] = [n.to_dict() for n in pw.sources(objs)]
        out["outputs"] = [n.to_dict() for n in pw.sinks(objs)]
        ai, ao = pw.auto_input(objs), pw.auto_output(objs)
        out["auto_input"], out["auto_output"] = (ai.name if ai else None), (ao.name if ao else pw.default_sink_name())
    except pw.PipeWireError as e:
        out["pipewire_error"] = str(e)
    if a.tones:
        out["tones"] = lib.search("")
        out["setlists"] = lib.setlists()
    a.json = True
    a.compact = True
    emit(a, out)


# ----------------------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="guitar-studio", description="Omarchy Guitar Studio - Cube Baby Unleashed")
    p.add_argument("--version", action="version", version=f"guitar-studio {__version__}")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine-readable output")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="COMMAND")

    def add(name, fn, help_, **kw):
        sp = sub.add_parser(name, parents=[common], help=help_, description=help_, **kw)
        sp.set_defaults(fn=fn)
        return sp

    add("doctor", cmd_doctor, "check dependencies, devices and permissions")
    d = add("devices", cmd_devices, "list USB devices and PipeWire inputs/outputs")
    d.add_argument("--all", action="store_true", help="all USB devices, not only known ones")
    add("status", cmd_status, "pedal, monitoring, JBL and recording status")
    add("diagnose", cmd_diagnose, "full diagnostic report (no serials, no MACs)")
    lg = add("logs", cmd_logs, "show the event log")
    lg.add_argument("-n", type=int, default=50)

    s = add("start", cmd_start, "start live monitoring (muted start, ramped, capped)")
    s.add_argument("--input")
    s.add_argument("--output")
    s.add_argument("--volume", type=float)
    s.add_argument("--latency", type=int)
    add("stop", cmd_stop, "stop monitoring with a fade-out")
    add("panic", cmd_panic, "emergency: mute and stop all audio from this app now")
    v = add("volume", cmd_volume, "get/set monitoring volume (percent, capped)")
    v.add_argument("percent", type=float, nargs="?")
    la = add("latency", cmd_latency, "requested vs measured latency; set frames (64-1024)")
    la.add_argument("frames", type=int, nargs="?")
    r = add("route", cmd_route, "list or choose input/output (persistent node names)")
    r.add_argument("action", choices=["list", "input", "output"])
    r.add_argument("name", nargs="?")
    m = add("meter", cmd_meter, "stream input level as JSON lines")
    m.add_argument("--input")
    m.add_argument("--seconds", type=float)
    t = add("tuner", cmd_tuner, "chromatic tuner (JSON lines; standard EADGBE reference)")
    t.add_argument("--input")
    t.add_argument("--seconds", type=float)

    pe = add("pedal", cmd_pedal, "Cube Baby: info, inspect, backup, live edit, IRs")
    pe.add_argument("action", choices=["info", "inspect", "backup", "backups", "presets", "get", "set", "save",
                                       "restore", "loopback", "bypass", "ir", "params", "label-type"])
    pe.add_argument("rest", nargs="*")
    pe.add_argument("--slot")
    pe.add_argument("--saved", action="store_true", help="presets: show persistent values instead of live")
    pe.add_argument("--no-irs", action="store_true")
    pe.add_argument("--label")
    pe.add_argument("--yes", action="store_true", help="confirm a persistent write (backup is automatic)")
    pe.add_argument("--distance", type=float, default=0.6)
    pe.add_argument("--dest")

    mi = add("midi", cmd_midi, "passive MIDI/SysEx monitor and command history")
    mi.add_argument("action", choices=["monitor", "history"])
    mi.add_argument("-n", type=int, default=100)

    pr = add("preset", cmd_preset, "pedal presets A/B/C")
    pr.add_argument("action", choices=["list", "select", "export", "import", "rename"])
    pr.add_argument("slot", nargs="?")
    pr.add_argument("--file")
    pr.add_argument("--name")
    pr.add_argument("--overwrite", action="store_true")

    to = add("tone", cmd_tone, "tone library and AI Tone Studio")
    to.add_argument("action", choices=["generate", "apply", "undo", "list", "search", "show", "save", "fav",
                                       "delete", "export", "import"])
    to.add_argument("arg", nargs="*")
    for opt in ("--slot", "--variant", "--save", "--artist", "--song", "--genre", "--tags", "--tag", "--file", "--name"):
        to.add_argument(opt)
    for flag in ("--apply", "--ai", "--with-volume", "--favorites", "--off", "--overwrite"):
        to.add_argument(flag, action="store_true")

    sl = add("setlist", cmd_setlist, "setlists of tones")
    sl.add_argument("action", choices=["list", "show", "save"])
    sl.add_argument("name", nargs="?")
    sl.add_argument("tones", nargs="*")

    au = add("automation", cmd_automation, "switch tones at timestamps during a song")
    au.add_argument("action", choices=["check", "run"])
    au.add_argument("file")
    au.add_argument("--backing")
    au.add_argument("--mpris", action="store_true")
    au.add_argument("--player")

    fx = add("fx", cmd_fx, "Linux effects chain (PipeWire filter-chain)")
    fx.add_argument("action", choices=["list", "on", "off", "set", "lv2"])
    fx.add_argument("effect", nargs="?")
    fx.add_argument("pairs", nargs="*")

    rc = add("record", cmd_record, "record the guitar input (WAV/FLAC)")
    rc.add_argument("action", choices=["start", "stop", "status", "list"])
    rc.add_argument("--format", default="wav", choices=["wav", "flac"])
    rc.add_argument("--input")
    rc.add_argument("--name")

    bk = add("backing", cmd_backing, "local backing tracks (opt-in playback, capped volume)")
    bk.add_argument("action", choices=["play", "stop", "volume", "status", "list"])
    bk.add_argument("file", nargs="?")
    bk.add_argument("--volume", type=float)
    bk.add_argument("--output")

    me = add("metronome", cmd_metronome, "click track")
    me.add_argument("action", choices=["start", "stop"])
    me.add_argument("--bpm", type=float, default=100)
    me.add_argument("--beats", type=int, default=4)
    me.add_argument("--volume", type=float)

    jb = add("jbl", cmd_jbl, "JBL Boombox 4: status, USB-C/Bluetooth transport, codecs, latency lab")
    jb.add_argument("action", nargs="?", default="status",
                    choices=["status", "battery", "connect", "codecs", "latency", "optimize", "profile",
                             "benchmark", "results", "restore-defaults"])
    jb.add_argument("arg", nargs="?", help="connect: usb|bluetooth|auto; profile: ultra|performance|balanced|hq; "
                                           "codecs: <codec> to switch")
    jb.add_argument("--yes", action="store_true", help="authorize playing short low-volume test bursts")
    jb.add_argument("--measure", action="store_true", help="latency: run the acoustic measurement")
    jb.add_argument("--mic", help="PipeWire source to listen with (default: the Fifine)")
    jb.add_argument("--target", choices=["usb", "bluetooth", "auto"], help="latency: which transport to test")
    jb.add_argument("--bursts", type=int, default=10)
    jb.add_argument("--volume", type=float, help="test stream volume %% (never above the cap)")
    jb.add_argument("--quantum", type=int, choices=[64, 128, 256, 512])
    jb.add_argument("--restart", action="store_true", help="profile: restart running monitoring (ramped)")
    jb.add_argument("--no-bt-connect", action="store_true", help="connect: do not ask BlueZ to connect")

    cf = add("config", cmd_config, "show or change preferences")
    cf.add_argument("key", nargs="?")
    cf.add_argument("value", nargs="?")
    cf.add_argument("--yes", action="store_true")

    sc = add("scene", cmd_scene, "Guitar Mode scene (no sound unless --start)")
    sc.add_argument("name", choices=["guitar-mode"])
    sc.add_argument("--tone")
    sc.add_argument("--start", action="store_true")
    sc.add_argument("--open-panel", action="store_true")

    ui = add("ui-state", cmd_ui_state, "JSON snapshot for the Omarchy panel")
    ui.add_argument("--demo", help="labelled demo snapshot: studio | offline | error | lab (no hardware access)")
    ui.add_argument("--pedal", action="store_true")
    ui.add_argument("--tones", action="store_true")

    sv = sub.add_parser("_supervise")
    sv.add_argument("--input", required=True)
    sv.add_argument("--output", required=True)
    sv.add_argument("--volume", type=float, required=True)
    sv.add_argument("--latency", type=int, required=True)
    sv.add_argument("--transport-mode")
    sv.set_defaults(fn=lambda a: monitor.supervise(a.input, a.output, a.volume, a.latency, a.transport_mode))
    return p


def _post_parse(a):
    """Map positional leftovers onto named fields for the subcommands that take them."""
    rest = list(getattr(a, "rest", []) or [])
    if a.cmd == "pedal":
        a.pairs, a.state, a.path, a.ir_action, a.file, a.value = [], None, None, None, None, None
        if a.action == "set":
            a.pairs = rest
        elif a.action in ("loopback", "bypass"):
            a.state = rest[0] if rest else ("on" if a.action == "bypass" else None)
            if a.state not in (None, "on", "off"):
                raise CliError("loopback takes on|off")
        elif a.action == "restore":
            if not rest:
                raise CliError("restore needs a backup path (see: guitar-studio pedal backups)")
            a.path = rest[0]
        elif a.action == "ir":
            if not rest or rest[0] not in ("list", "export", "import"):
                raise CliError("pedal ir list|export|import")
            a.ir_action = rest[0]
            a.file = rest[1] if len(rest) > 1 else None
            if a.ir_action == "import" and not a.file:
                raise CliError("pedal ir import <file.wav> --slot N")
        elif a.action == "label-type":
            if len(rest) != 2:
                raise CliError("pedal label-type <0-8> <clean|crunch|high-gain|lead|any text>")
            a.value, a.label = int(rest[0]), rest[1]
        if a.slot is not None and a.action == "ir":
            a.slot = int(a.slot)
    if a.cmd == "tone":
        args = a.arg
        a.text = a.id = a.query = a.name = None
        a.ids = []
        if a.action == "generate":
            a.text = " ".join(args)
            if not a.text:
                raise CliError('tone generate "Artist - Song"')
        elif a.action in ("apply", "show", "fav", "delete"):
            if not args:
                raise CliError(f"tone {a.action} <id>")
            a.id = args[0]
        elif a.action in ("list", "search"):
            a.query = " ".join(args)
        elif a.action == "save":
            if not args:
                raise CliError("tone save <name> [--artist ..] [--song ..] [--tags a,b]")
            a.name = " ".join(args)
        elif a.action == "export":
            if not a.file:
                raise CliError("tone export [ids...] --file bundle.json")
            a.ids = args
        elif a.action == "import":
            a.file = args[0] if args else a.file
            if not a.file:
                raise CliError("tone import <file>")
    if a.cmd == "preset" and a.action == "select" and not a.slot:
        raise CliError("preset select A|B|C")
    if a.cmd == "preset" and a.action == "rename" and (not a.slot or a.name is None):
        raise CliError('preset rename A --name "Clean"')
    if a.cmd == "preset" and a.action == "import" and not a.file:
        a.file = a.slot
        if not a.file:
            raise CliError("preset import <file>")
    if a.cmd == "fx" and a.action in ("on", "off", "set") and not a.effect:
        raise CliError("fx on|off|set <gate|drive|eq|cab|delay|reverb> [key=value...]")
    if a.cmd == "backing" and a.action == "play" and not a.file:
        raise CliError("backing play <file>")
    if a.cmd == "backing" and a.action == "volume":
        if a.file is None:
            raise CliError("backing volume <percent>")
        a.percent = float(a.file)
    if a.cmd == "setlist" and a.action in ("show", "save") and not a.name:
        raise CliError(f"setlist {a.action} <name>")


def _fail(a, msg: str, kind: str, **extra) -> None:
    if getattr(a, "json", False):
        print(json.dumps({"ok": False, "error": msg, "type": kind, **extra}))
    else:
        print(f"guitar-studio: {msg}", file=sys.stderr)


def main(argv=None) -> int:
    parser = build_parser()
    a = parser.parse_args(argv)
    try:
        _post_parse(a)
        rc = a.fn(a)
        return int(rc or 0)
    except jobs.Cancelled as e:
        _fail(a, str(e), "Cancelled", cancelled=True)
        return 3
    except (CliError, PedalError, monitor.MonitorError, pw.PipeWireError, latencylab.LabError, FileNotFoundError, ValueError,
            RuntimeError) as e:
        _fail(a, str(e), type(e).__name__)
        return 2
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as e:
        # unexpected but known failure classes: still a clean, machine-readable error (never a traceback)
        _fail(a, f"{type(e).__name__}: {e}", type(e).__name__)
        return 1
    except KeyboardInterrupt:
        return 130
