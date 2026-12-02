.pragma library
// Pure panel logic (no QML types): command results, per-slot pending writes, optimistic overlay,
// formatting. Unit-tested with Node in CI (tests/qml/logic.test.mjs).

// ---------------------------------------------------------------- command results
function firstLine(s) {
  s = String(s || "").trim()
  if (!s) return ""
  var lines = s.split("\n").filter(function(l) { return l.trim() !== "" })
  var last = lines[lines.length - 1] || ""
  return last.replace(/^guitar-studio:\s*/, "").slice(0, 300)
}

// Success only when: exit code 0 AND stdout is valid JSON AND it is not {"ok": false}.
function parseResult(exitCode, stdout, stderr) {
  var text = String(stdout || "").trim()
  var data = null
  if (text) {
    try { data = JSON.parse(text) }
    catch (e) {
      // a JSON line may be followed/preceded by noise; try the last non-empty line
      var lines = text.split("\n").filter(function(l) { return l.trim() !== "" })
      try { data = JSON.parse(lines[lines.length - 1]) }
      catch (e2) {
        return { ok: false, data: null, cancelled: false,
                 error: "invalid response from guitar-studio" + (firstLine(stderr) ? ": " + firstLine(stderr) : "") }
      }
    }
  }
  if (exitCode !== 0) {
    return { ok: false, data: data, cancelled: !!(data && data.cancelled) || exitCode === 3,
             error: (data && data.error) || firstLine(stderr) || ("guitar-studio exited with code " + exitCode) }
  }
  if (data === null) return { ok: false, data: null, cancelled: false, error: firstLine(stderr) || "empty response from guitar-studio" }
  if (data && data.ok === false) return { ok: false, data: data, cancelled: !!data.cancelled, error: data.error || "failed" }
  // some commands exit 0 but report a refusal (e.g. `jbl connect` with no device): not a success
  if (data && typeof data.error === "string" && data.error) return { ok: false, data: data, cancelled: false, error: data.error }
  return { ok: true, data: data, cancelled: false, error: "" }
}

// ---------------------------------------------------------------- per-slot pending writes
// pending = { A: { gain: 5 }, B: { tone: 3 } }. Every change is bound to the slot it was made on.
function addPending(pending, slot, key, value) {
  var out = {}
  for (var s in pending) { out[s] = {}; for (var k in pending[s]) out[s][k] = pending[s][k] }
  if (!out[slot]) out[slot] = {}
  out[slot][key] = value
  return out
}

// -> [{ slot, values, args }] in slot order; the caller clears `pending` after taking.
function takePending(pending) {
  var batches = []
  var slots = Object.keys(pending || {}).sort()
  for (var i = 0; i < slots.length; i++) {
    var s = slots[i]
    var keys = Object.keys(pending[s])
    if (!keys.length) continue
    var values = {}
    var args = ["pedal", "set", "--slot", s]
    for (var j = 0; j < keys.length; j++) { values[keys[j]] = pending[s][keys[j]]; args.push(keys[j] + "=" + pending[s][keys[j]]) }
    batches.push({ slot: s, values: values, args: args })
  }
  return batches
}

// ---------------------------------------------------------------- optimistic overlay
function overlaySet(overlay, slot, key, value) { return addPending(overlay, slot, key, value) }

// Remove the given values from the overlay (after success the backend state is authoritative;
// after failure this *reverts* the optimistic value). Only entries still equal are removed, so a
// newer change made meanwhile is kept.
function overlayDrop(overlay, slot, values) {
  var out = addPending(overlay, slot, "__tmp", 0)
  delete out[slot].__tmp
  for (var k in values) if (out[slot][k] === values[k]) delete out[slot][k]
  if (!Object.keys(out[slot]).length) delete out[slot]
  return out
}

function displayValues(live, overlay, slot) {
  var out = {}
  var base = live || {}
  for (var k in base) out[k] = base[k]
  var o = (overlay || {})[slot] || {}
  for (var k2 in o) out[k2] = o[k2]
  return out
}

// ---------------------------------------------------------------- params / presets
var SECTIONS = [
  { key: "amp_on", title: "Amp", subtitle: "preamp & drive" },
  { key: "tone_on", title: "Tone", subtitle: "EQ" },
  { key: "mod_on", title: "Mod / Delay", subtitle: "modulation & echo" },
  { key: "cab_on", title: "Cab", subtitle: "speaker cabinet" },
  { key: "ir_on", title: "IR", subtitle: "impulse response" },
  { key: "amb_on", title: "Ambience", subtitle: "reverb" },
  { key: "", title: "Output", subtitle: "level" }
]

function groupParams(params, values, typeLabels) {
  var out = []
  for (var i = 0; i < SECTIONS.length; i++) {
    var sec = SECTIONS[i]
    var knobs = []
    var hasSwitch = false
    for (var j = 0; j < (params || []).length; j++) {
      var p = params[j]
      if (p.key === sec.key) hasSwitch = true
      if (p.kind === "switch" || (p.section || "") !== sec.key) continue
      var v = values && values[p.key] !== undefined ? values[p.key] : 0
      var disp = ""
      var label = p.label
      // amp model: the knob shows the number, the caption shows the user's name for it (if any)
      if (p.key === "type" && typeLabels && typeLabels[String(v)]) label = typeLabels[String(v)]
      knobs.push({ key: p.key, label: label, value: v, max: p.max, display: disp,
                   note: (p.note ? p.note + " " : "") + "[evidence: " + p.evidence + "]" })
    }
    if (!knobs.length) continue
    out.push({ key: sec.key, title: sec.title, subtitle: sec.subtitle, knobs: knobs,
               toggleable: hasSwitch, on: !hasSwitch || !!(values && values[sec.key] > 0) })
  }
  return out
}

function presetDetail(values, typeLabels) {
  if (!values) return ""
  var parts = []
  if (values.type !== undefined) parts.push((typeLabels && typeLabels[String(values.type)]) || ("Model " + values.type))
  if (values.gain !== undefined) parts.push("Gain " + values.gain)
  var fx = []
  if (values.mod_on > 0) fx.push("Mod")
  if (values.cab_on > 0) fx.push("Cab")
  if (values.reverb > 0) fx.push("Rev")
  if (fx.length) parts.push(fx.join("+"))
  return parts.join(" · ")
}

// ---------------------------------------------------------------- formatting
function latText(l) {
  if (!l) return "no valid detection"
  return "median " + l.median + " ms · p95 " + l.p95 + " · jitter " + l.jitter_std + " ms (n=" + l.n + ")"
}

function msText(frames, rate) { return (frames / (rate || 48000) * 1000).toFixed(2) }

function transportName(k) { return k === "usb" ? "USB-C" : k === "bluetooth" ? "Bluetooth" : k === "auto" ? "Auto" : (k || "—") }

function toneMatches(tone, q) {
  q = String(q || "").toLowerCase().trim()
  if (!q) return true
  return (tone.name + " " + tone.artist + " " + tone.song + " " + tone.genre + " " + (tone.tags || []).join(" ")).toLowerCase().indexOf(q) >= 0
}

function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)) }

// Demo meter: a plucked-string envelope, deterministic for screenshots.
function demoLevel(ms) {
  var phase = (ms % 2400) / 2400
  var env = Math.exp(-phase * 3.2)
  return -42 + 36 * env + 2 * Math.sin(ms / 47)
}

// ---------------------------------------------------------------- Linux FX (PipeWire filter-chain)
// UI value = backend value * scale. Ranges mirror the clamps in dsp/chain.py (EQ is cuts only).
var FX_ORDER = ["gate", "drive", "eq", "cab", "delay", "reverb"]
var FX_TITLES = { gate: "Gate", drive: "Drive", eq: "EQ", cab: "Cab IR", delay: "Delay", reverb: "Reverb" }
var FX_SPECS = {
  gate: [{ key: "threshold_db", label: "Thresh", from: -80, to: -20, step: 1, scale: 1, unit: "" }],
  drive: [{ key: "amount", label: "Drive", from: 0, to: 100, step: 1, scale: 100, unit: "%" },
          { key: "tone_hz", label: "Tone", from: 1500, to: 9000, step: 100, scale: 0.001, unit: "k" }],
  eq: [{ key: "low_db", label: "Low", from: -12, to: 0, step: 0.5, scale: 1, unit: "" },
       { key: "mid_db", label: "Mid", from: -12, to: 0, step: 0.5, scale: 1, unit: "" },
       { key: "high_db", label: "High", from: -12, to: 0, step: 0.5, scale: 1, unit: "" }],
  cab: [],
  delay: [{ key: "time_ms", label: "Time", from: 20, to: 2000, step: 10, scale: 1, unit: "" },
          { key: "mix", label: "Mix", from: 0, to: 60, step: 1, scale: 100, unit: "%" }],
  reverb: [{ key: "seconds", label: "Decay", from: 0.2, to: 6, step: 0.1, scale: 1, unit: "s" },
           { key: "mix", label: "Mix", from: 0, to: 60, step: 1, scale: 100, unit: "%" }]
}

function fxBlocks(fx, overlay) {
  var out = []
  for (var i = 0; i < FX_ORDER.length; i++) {
    var name = FX_ORDER[i]
    var cur = (fx || {})[name] || {}
    var ov = (overlay || {})[name] || {}
    var knobs = []
    var specs = FX_SPECS[name]
    for (var j = 0; j < specs.length; j++) {
      var sp = specs[j]
      var raw = ov[sp.key] !== undefined ? ov[sp.key] : cur[sp.key]
      var ui = sp.key === "tone_hz" ? Number(raw || 0) : Number(raw || 0) * sp.scale
      var disp = sp.key === "tone_hz" ? (ui / 1000).toFixed(1) + "k" : (sp.step < 1 ? ui.toFixed(1) : Math.round(ui)) + sp.unit
      knobs.push({ key: sp.key, label: sp.label, value: ui, from: sp.from, to: sp.to, step: sp.step, display: disp, max: sp.to })
    }
    out.push({ key: name, title: FX_TITLES[name], on: ov.enabled !== undefined ? ov.enabled : !!cur.enabled, knobs: knobs,
               subtitle: name === "cab" ? (cur.ir ? String(cur.ir).split("/").pop() : "no IR file") : "" })
  }
  return out
}

function fxBackendValue(name, key, ui) {
  var specs = FX_SPECS[name] || []
  for (var i = 0; i < specs.length; i++) if (specs[i].key === key) return key === "tone_hz" ? Math.round(ui) : ui / specs[i].scale
  return ui
}
