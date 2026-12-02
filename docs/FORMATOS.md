# Formatos abertos

Todos são JSON UTF-8 com campo `format` versionado. Mudanças incompatíveis sobem a versão.

## `ogs-tone/1`

```json
{
  "format": "ogs-tone/1",
  "id": "numb-solo",
  "name": "Numb solo",
  "artist": "Pink Floyd", "song": "Comfortably Numb", "genre": "",
  "tags": ["generated"], "favorite": true,
  "variant": "guitar",
  "pedal": {"gain": 5, "tone": 7, "reverb": 7, "modulation": 8, "time": 15, "mix": 24, "feedback": 44,
            "mod_on": 1, "cab_on": 1, "amp_on": 1},
  "linux_fx": {"gate": {"enabled": true, "threshold_db": -50}},
  "notes": "", "source": "generated|pedal|manual",
  "created": "2026-12-01T21:40:00", "updated": "2026-12-01T21:40:00"
}
```

`pedal` usa as chaves de [MAPA-DE-PARAMETROS.md](MAPA-DE-PARAMETROS.md); chaves desconhecidas são
ignoradas ao aplicar; valores são limitados às faixas documentadas.

## `ogs-tone-bundle/1` — `{"format", "exported", "tones": [ogs-tone/1, …]}` (compartilhamento)

## `ogs-setlist/1` — `{"format", "name", "items": [{"tone": "<id>", "song": "...", "timeline": "arquivo"}]}`

## `ogs-pedal-backup/1` — diretório com `manifest.json` (sha256 de cada arquivo) e binários brutos:
`presets-persistent.bin` (48 B), `presets-live.bin`, `loopback.bin`, `irs.bin` (32 KiB).

## Timeline de automação (texto)

```
# song: exemplo
00:00  A            # slot A (valores salvos)
00:45  tone:numb-solo
02:10  Distorcao    # texto livre = nome de tom na biblioteca
03:15  A
```
