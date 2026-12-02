// Unit tests for qml/lib/logic.js (pure JS, loaded the way QML does: `.pragma library` + globals).
// Run: node --test tests/qml/
import { test } from "node:test"
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import vm from "node:vm"

const src = readFileSync(new URL("../../qml/lib/logic.js", import.meta.url), "utf8").replace(/^\.pragma library/m, "")
const L = vm.createContext({})
vm.runInContext(src, L)

test("parseResult: success only for exit 0 + valid JSON", () => {
  assert.equal(L.parseResult(0, '{"ok":true}', "").ok, true)
  assert.equal(L.parseResult(0, "", "").ok, false)                       // empty stdout
  const bad = L.parseResult(0, "not json", "Traceback: boom")
  assert.equal(bad.ok, false)
  assert.match(bad.error, /invalid response.*boom/)
})

test("parseResult: non-zero exit, stderr and cancel", () => {
  const r = L.parseResult(2, '{"ok":false,"error":"pedal busy"}', "")
  assert.equal(r.ok, false); assert.equal(r.error, "pedal busy")
  assert.equal(L.parseResult(1, "", "guitar-studio: no device\n").error, "no device")
  assert.equal(L.parseResult(5, "", "").error, "guitar-studio exited with code 5")
  assert.equal(L.parseResult(3, '{"ok":false,"cancelled":true,"error":"cancelled"}', "").cancelled, true)
  assert.equal(L.parseResult(3, "", "").cancelled, true)
})

test("parseResult: exit 0 but refusal is not success", () => {
  assert.equal(L.parseResult(0, '{"ok":false,"error":"x"}', "").ok, false)
  assert.equal(L.parseResult(0, '{"error":"no JBL"}', "").ok, false)
  assert.equal(L.parseResult(0, 'log line\n{"ok":true}', "").ok, true)   // JSON on last line
})

test("debounced writes stay bound to the slot they were made on", () => {
  let p = {}
  p = L.addPending(p, "A", "gain", 5)
  p = L.addPending(p, "B", "tone", 3)     // user switched slot before the debounce fired
  p = L.addPending(p, "A", "gain", 6)
  const batches = L.takePending(p)
  assert.equal(batches.length, 2)
  assert.deepEqual(JSON.parse(JSON.stringify(batches[0].args)), ["pedal", "set", "--slot", "A", "gain=6"])
  assert.deepEqual(JSON.parse(JSON.stringify(batches[1].args)), ["pedal", "set", "--slot", "B", "tone=3"])
})

test("addPending does not mutate its input", () => {
  const p = { A: { gain: 1 } }
  L.addPending(p, "A", "gain", 2)
  assert.equal(p.A.gain, 1)
})

test("overlayDrop reverts the failed value but keeps a newer one", () => {
  let o = L.overlaySet({}, "A", "gain", 5)
  o = L.overlaySet(o, "A", "tone", 2)
  let r = L.overlayDrop(o, "A", { gain: 5 })
  assert.equal(r.A.gain, undefined); assert.equal(r.A.tone, 2)
  o = L.overlaySet(o, "A", "gain", 7)                   // newer edit while the write of 5 was in flight
  r = L.overlayDrop(o, "A", { gain: 5 })
  assert.equal(r.A.gain, 7)
  assert.equal(L.overlayDrop(L.overlaySet({}, "B", "x", 1), "B", { x: 1 }).B, undefined)
})

test("displayValues overlays only the current slot", () => {
  const v = L.displayValues({ gain: 1, tone: 1 }, { A: { gain: 9 }, B: { tone: 9 } }, "A")
  assert.equal(v.gain, 9); assert.equal(v.tone, 1)
})

test("groupParams: sections, switches, amp-type caption", () => {
  const params = [
    { key: "type", label: "Amp type", max: 8, section: "amp_on", evidence: "x" },
    { key: "gain", label: "Gain", max: 7, section: "amp_on", evidence: "x" },
    { key: "amp_on", kind: "switch", max: 1, section: "", evidence: "x" },
    { key: "volume", label: "Volume", max: 127, section: "", evidence: "x" },
  ]
  const g = L.groupParams(params, { type: 2, gain: 3, amp_on: 0, volume: 60 }, { "2": "Clean" })
  assert.equal(g.length, 2)
  assert.equal(g[0].title, "Amp"); assert.equal(g[0].toggleable, true); assert.equal(g[0].on, false)
  assert.equal(g[0].knobs[0].label, "Clean"); assert.equal(g[0].knobs[0].value, 2)
  assert.equal(L.groupParams(params, { type: 4 }, {})[0].knobs[0].label, "Amp type")
  assert.equal(g[1].title, "Output"); assert.equal(g[1].on, true)
})

test("Linux FX: UI <-> backend scaling round-trips", () => {
  assert.equal(L.fxBackendValue("drive", "amount", 40), 0.4)
  assert.equal(L.fxBackendValue("drive", "tone_hz", 5500), 5500)
  assert.equal(L.fxBackendValue("reverb", "mix", 20), 0.2)
  const b = L.fxBlocks({ drive: { enabled: true, amount: 0.4, tone_hz: 5500 } }, { drive: { amount: 0.5 } })
  const drive = b.find(x => x.key === "drive")
  assert.equal(drive.on, true); assert.equal(drive.knobs[0].value, 50); assert.equal(drive.knobs[1].display, "5.5k")
  assert.equal(b.length, 6)
})

test("formatting helpers", () => {
  assert.equal(L.msText(256), "5.33")
  assert.equal(L.transportName("usb"), "USB-C")
  assert.equal(L.latText(null), "no valid detection")
  assert.equal(L.clamp(30, 0, 20), 20)
  assert.equal(L.toneMatches({ name: "Numb", artist: "Pink Floyd", song: "", genre: "", tags: ["lead"] }, "floyd"), true)
  assert.equal(L.firstLine("a\n\nguitar-studio: last\n"), "last")
})
