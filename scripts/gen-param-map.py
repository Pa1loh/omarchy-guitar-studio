"""Regenerates docs/MAPA-DE-PARAMETROS.md from backend/guitar_studio/cubebaby/variants.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from guitar_studio.cubebaby.variants import AC, GUITAR  # noqa: E402

out = ["# Mapa de parâmetros do Cube Baby", "",
       "Gerado por `scripts/gen-param-map.py` a partir de `variants.py` — não edite à mão.", "",
       "Endereço ao vivo (RAM, volátil): banco 5, `0x80000000 + slot*16 + offset` (slot A=0, B=1, C=2).",
       "Endereço persistente: banco 5, `slot*16 + offset` (gravado só com `pedal save --yes`, após backup).",
       "Todos os valores são u8, mínimo 0.", ""]
for v in (GUITAR, AC):
    out += [f"## {v.name} — chip `0x{v.chip_id:04X}`", "", "Fontes: " + ", ".join(v.sources), "",
            "| Offset | Chave | Rótulo | Máx | Tipo | Liga/desliga | Evidência | Nota |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for p in sorted(v.params, key=lambda p: p.offset):
        out.append(f"| `0x{p.offset:02X}` | `{p.key}` | {p.label} | {p.maximum} | {p.kind} | {p.section or '—'} | {p.evidence} | {p.note} |")
    out += ["| `0x0D–0x0F` | — | não usados (00) | — | — | — | terceiros | nunca escritos |", ""]
    if v.factory_presets:
        out += ["Presets de fábrica (tabela do CubeSuite, via cubebaby-editor):", "", "```",
                *[v.factory_presets[i * 16:(i + 1) * 16].hex(" ") for i in range(3)], "```", ""]
out += ["## Observações", "",
        "- **TYPE (Guitar)**: 9 modelos de amplificador; nenhum projeto aberto publica os nomes. Rotule após ouvir:",
        "  `guitar-studio pedal label-type 6 high-gain`. O AI Tone Studio só altera TYPE quando há rótulos.",
        "- **MODULATION (Guitar)**: bipolar — 0–6 chorus, 7–8 desligado, 9–15 phaser. Profundidade crescente",
        "  rumo aos extremos é **inferida**.",
        "- **TIME (Guitar)**: 0–31, escala em ms não calibrada.",
        "- O Cube Baby (Guitar) não tem MID, compressor nem noise gate próprios; o projeto oferece esses",
        "  processamentos no Linux (ver `guitar-studio fx`)."]
Path(__file__).resolve().parents[1].joinpath("docs/MAPA-DE-PARAMETROS.md").write_text("\n".join(out) + "\n")
