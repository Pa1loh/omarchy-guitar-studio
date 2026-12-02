"""Local tone library and setlists.

Open, versioned JSON formats (docs/FORMATS.md):
  ogs-tone/1         one tone per file in ~/.local/share/omarchy-guitar-studio/tones/<id>.json
  ogs-tone-bundle/1  export/import/share many tones in one file
  ogs-setlist/1      ordered songs -> tone ids (+ optional timeline)
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
from pathlib import Path

from .. import paths

TONE_FORMAT = "ogs-tone/1"
BUNDLE_FORMAT = "ogs-tone-bundle/1"
SETLIST_FORMAT = "ogs-setlist/1"


def slug(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:60] or "tone"


def _norm(t: str) -> str:
    return unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()


def validate(tone: dict) -> dict:
    if tone.get("format") != TONE_FORMAT:
        raise ValueError(f"not an {TONE_FORMAT} document")
    if not tone.get("name"):
        raise ValueError("tone needs a name")
    if not isinstance(tone.get("pedal", {}), dict):
        raise ValueError("pedal must be an object")
    tone.setdefault("id", slug(tone["name"]))
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", tone["id"]):
        raise ValueError("invalid tone id")
    for k, default in (("tags", []), ("favorite", False), ("linux_fx", {}), ("artist", ""), ("song", ""),
                       ("genre", ""), ("notes", ""), ("variant", "guitar"), ("pedal", {})):
        tone.setdefault(k, default)
    return tone


def new_tone(name: str, pedal: dict, variant: str = "guitar", **meta) -> dict:
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    return validate({"format": TONE_FORMAT, "name": name, "variant": variant, "pedal": dict(pedal),
                     "created": now, "updated": now, **meta})


def path_for(tone_id: str) -> Path:
    return paths.TONES / f"{tone_id}.json"


def save(tone: dict, overwrite: bool = True) -> dict:
    tone = validate(dict(tone))
    paths.ensure(paths.TONES)
    p = path_for(tone["id"])
    if p.exists() and not overwrite:
        raise FileExistsError(tone["id"])
    tone["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    p.write_text(json.dumps(tone, indent=2, ensure_ascii=False) + "\n")
    return tone


def load(tone_id: str) -> dict:
    p = path_for(slug(tone_id))
    if not p.exists():
        matches = search(tone_id)
        if len(matches) == 1:
            return matches[0]
        raise FileNotFoundError(f"tone '{tone_id}' not found")
    return validate(json.loads(p.read_text()))


def all_tones() -> list[dict]:
    if not paths.TONES.exists():
        return []
    out = []
    for p in sorted(paths.TONES.glob("*.json")):
        try:
            out.append(validate(json.loads(p.read_text())))
        except (ValueError, OSError):
            continue
    return out


def search(query: str = "", tag: str | None = None, favorites: bool = False,
           artist: str | None = None, genre: str | None = None) -> list[dict]:
    q = _norm(query)
    res = []
    for t in all_tones():
        hay = _norm(" ".join([t["name"], t["artist"], t["song"], t["genre"], " ".join(t["tags"]), t["notes"]]))
        if q and not all(w in hay for w in q.split()):
            continue
        if tag and _norm(tag) not in [_norm(x) for x in t["tags"]]:
            continue
        if favorites and not t["favorite"]:
            continue
        if artist and _norm(artist) not in _norm(t["artist"]):
            continue
        if genre and _norm(genre) not in _norm(t["genre"]):
            continue
        res.append(t)
    res.sort(key=lambda t: (not t["favorite"], t["artist"].lower(), t["name"].lower()))
    return res


def delete(tone_id: str) -> bool:
    p = path_for(slug(tone_id))
    if p.exists():
        p.unlink()
        return True
    return False


def set_favorite(tone_id: str, on: bool) -> dict:
    t = load(tone_id)
    t["favorite"] = on
    return save(t)


def export_bundle(ids: list[str] | None, dest: str | Path) -> dict:
    tones = [load(i) for i in ids] if ids else all_tones()
    doc = {"format": BUNDLE_FORMAT, "exported": time.strftime("%Y-%m-%dT%H:%M:%S"), "tones": tones}
    Path(dest).write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    return {"file": str(dest), "count": len(tones)}


def import_file(src: str | Path, overwrite: bool = False) -> dict:
    doc = json.loads(Path(src).read_text())
    tones = doc["tones"] if doc.get("format") == BUNDLE_FORMAT else [doc]
    added, skipped = [], []
    for t in tones:
        t = validate(dict(t))
        if path_for(t["id"]).exists() and not overwrite:
            skipped.append(t["id"])
            continue
        save(t)
        added.append(t["id"])
    return {"added": added, "skipped": skipped}


# ------------------------------------------------------------------------ setlists
def setlist_path(name: str) -> Path:
    return paths.SETLISTS / f"{slug(name)}.json"


def setlist_save(name: str, items: list[dict]) -> dict:
    paths.ensure(paths.SETLISTS)
    doc = {"format": SETLIST_FORMAT, "name": name, "items": items}
    for it in items:
        if "tone" not in it:
            raise ValueError("every setlist item needs a 'tone' id")
    setlist_path(name).write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    return doc


def setlists() -> list[dict]:
    if not paths.SETLISTS.exists():
        return []
    out = []
    for p in sorted(paths.SETLISTS.glob("*.json")):
        try:
            d = json.loads(p.read_text())
            if d.get("format") == SETLIST_FORMAT:
                out.append(d)
        except ValueError:
            pass
    return out


def setlist_load(name: str) -> dict:
    return json.loads(setlist_path(name).read_text())
