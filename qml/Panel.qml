import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "components"
import "views"
import "lib/logic.js" as L

// Omarchy Guitar Studio — bar widget, Quick Panel and Studio window.
// This file is the controller: state polling, the command queue and every action. Views are pure
// QtQuick and only call the functions below. No hardware logic lives in QML: every action is a
// `guitar-studio` CLI call, and success is shown only after the CLI reports it.
Panel {
  id: root
  moduleName: "pa1loh.guitar-studio"
  ipcTarget: "pa1loh.guitar-studio"
  manageIpc: false

  // ------------------------------------------------------------------ design tokens
  ThemeTokens {
    id: theme
    mode: root.st && root.st.config && root.st.config.ui_theme === "studio" ? "studio" : "omarchy"
    scale: Style.fontScale
    omarchyForeground: Commons.Color.foreground
    omarchyBackground: Commons.Color.background
    omarchyAccent: Commons.Color.accent
    omarchyUrgent: Commons.Color.urgent || "#f38ba8"
    monoFamily: root.bar ? root.bar.fontFamily : Style.fontFamily
    sansFamily: "Noto Sans"
  }
  readonly property ThemeTokens t: theme

  // ------------------------------------------------------------------ state
  property var st: null
  property string backendError: ""
  property var level: null
  property var tuner: null
  property bool tunerOn: false
  property string message: ""
  property string messageKind: "info"
  property var busy: ({})                 // key -> true while a command for that control runs
  property var queue: []
  property var pending: ({})              // per-slot parameter writes waiting for the debounce
  property var overlay: ({})              // optimistic values (reverted on failure)
  property var pendingVolume: null
  property string pendingTransport: ""
  property string pendingProfile: ""
  property string armed: ""               // two-press confirmations
  property var codecInfo: null
  property var dev: null
  property var history: []
  property var irs: null
  property var irPreview: null
  property var backingFiles: null
  property var generated: null
  property int studioTab: 0
  property bool studioOpen: false
  property int paramCursor: 0
  property real demoClock: 0
  property int pollCount: 0
  property bool pedalDirty: true

  readonly property var views: ["Studio", "Tone Library", "Practice", "JBL", "Settings", "Dev Tools"]
  readonly property bool demo: !!(st && st.demo)
  readonly property var extras: st && st.demo_extras ? st.demo_extras : ({})
  readonly property bool pedalOn: !!(st && st.pedal && st.pedal.connected && !st.pedal.error)
  readonly property bool pedalError: !!(st && st.pedal && st.pedal.error)
  readonly property bool monitoring: !!(st && st.monitor && st.monitor.running)
  readonly property var variant: st && st.pedal ? (st.pedal.variant || null) : null
  readonly property string slot: st && st.config ? (st.config.slot || "A") : "A"
  readonly property var params: variant ? variant.params : []
  readonly property var tr: st ? st.transport : null
  readonly property var cfg: st && st.config ? st.config : ({})
  readonly property real volume: pendingVolume !== null ? pendingVolume : (cfg.volume || 0)
  readonly property real volumeCap: cfg.volume_cap || 20
  readonly property var typeLabels: cfg.amp_type_labels || ({})
  readonly property var slotNames: cfg.slot_names || ({})
  readonly property string confirmedTransport: tr && tr.active && tr.active.linked_to && tr.active.linked_to.length === 1
                                               ? tr.active.linked_to[0].transport : ""
  readonly property bool recording: !!(st && st.record && st.record.running)

  function values(s) { return L.displayValues(st && st.pedal && st.pedal.live ? st.pedal.live[s] : null, overlay, s) }
  function savedValues(s) { return st && st.pedal && st.pedal.saved ? st.pedal.saved[s] : null }
  function isEdited(s) {
    return !!(st && st.pedal && st.pedal.modified && st.pedal.modified.indexOf(s) >= 0) || !!overlay[s]
  }
  function slotName(s) { return slotNames[s] || "" }
  function isBusy(k) { return !!busy[k] }
  function setBusy(k, v) { var b = Object.assign({}, busy); if (v) b[k] = true; else delete b[k]; busy = b }
  function cli() { return Qt.resolvedUrl("../bin/guitar-studio").toString().replace("file://", "") }

  function notify(text, kind) {
    message = text
    messageKind = kind || "info"
    msgTimer.interval = kind === "error" ? 15000 : kind === "busy" ? 180000 : 7000
    msgTimer.restart()
  }
  Timer { id: msgTimer; onTriggered: root.message = "" }

  // ------------------------------------------------------------------ state polling
  CliCall {
    id: stateCall
    onDone: function(res) {
      if (!res.ok) { root.backendError = res.error; return }
      root.backendError = ""
      var s = res.data
      // Without --pedal the snapshot has no preset data: keep the last one instead of blanking knobs.
      if (s.pedal && s.pedal.connected && !s.pedal.variant && !s.pedal.error && root.st && root.st.pedal && root.st.pedal.variant)
        s.pedal = root.st.pedal
      root.st = s
      if (s.demo_extras) {
        if (s.demo_extras.codecs) root.codecInfo = s.demo_extras.codecs
        if (s.demo_extras.irs && !root.irs) root.irs = s.demo_extras.irs
        if (s.demo_extras.backing) root.backingFiles = s.demo_extras.backing
      }
    }
  }
  readonly property bool visibleUi: root.opened || root.studioOpen
  function refresh() {
    if (stateCall.running) return
    // Never open the pedal's MIDI port while a write is queued or running (single-client rawmidi).
    var pedalOk = !quickCall.running && !Object.keys(pending).length && queue.length === 0
    // Saved presets only change when we write them: read the pedal on open, after pedal commands,
    // and every 4th poll (catches re-plugs) instead of every 2.5 s.
    var needPedal = pedalDirty || !(st && st.pedal && (st.pedal.variant || st.pedal.error)) || (pollCount % 4 === 0)
    pollCount++
    var args = [cli(), "ui-state"]
    if (visibleUi) { if (pedalOk && needPedal) { args.push("--pedal"); pedalDirty = false } args.push("--tones") }
    stateCall.start(args)
  }
  Timer {
    interval: root.visibleUi ? 2500 : 15000
    running: true; repeat: true; triggeredOnStart: true
    onTriggered: root.refresh()
  }
  onOpenedChanged: if (opened) { pedalDirty = true; refresh() } else { armed = ""; tunerOn = studioOpen && tunerOn }

  // ------------------------------------------------------------------ streams: meter / tuner
  Process {
    id: meterProc
    command: [root.cli(), "meter"]
    running: root.visibleUi && !root.tunerOn && !root.demo && (root.pedalOn || root.monitoring)
    stdout: SplitParser { onRead: function(line) { try { root.level = JSON.parse(line) } catch (e) {} } }
    onRunningChanged: if (!running) root.level = null
  }
  Process {
    id: tunerProc
    command: [root.cli(), "tuner"]
    running: root.visibleUi && root.tunerOn && !root.demo
    stdout: SplitParser { onRead: function(line) { try { root.tuner = JSON.parse(line) } catch (e) {} } }
    onRunningChanged: if (!running) root.tuner = null
  }
  Timer {                                    // demo meter/tuner: labelled DEMO in the UI
    interval: 50; repeat: true
    running: root.demo && root.visibleUi
    onTriggered: {
      root.demoClock += 50
      var d = L.demoLevel(root.demoClock)
      root.level = { peak_db: Math.round(d * 10) / 10, rms_db: Math.round((d - 9) * 10) / 10, clip_hold: false }
      if (root.tunerOn) root.tuner = { pitch: { note: "A2", cents: Math.round(Math.sin(root.demoClock / 900) * 12),
                                                freq: 110.0, string: "A", string_cents: 3, in_tune: Math.abs(Math.sin(root.demoClock / 900) * 12) < 5 } }
    }
  }

  // ------------------------------------------------------------------ command queue
  CliCall { id: quickCall; onDone: function(res, job) { root.finishJob(res, job); root.pump() } }
  CliCall { id: longCall; onDone: function(res, job) { root.finishJob(res, job) } }
  CliCall { id: panicCall; onDone: function(res) {
      root.notify(res.ok ? "PANIC: monitoring, playback and every test stopped" + (res.data.jobs_cancelled && res.data.jobs_cancelled.length
                    ? " (" + res.data.jobs_cancelled.map(function(j) { return j.kind }).join(", ") + " cancelled)" : "")
                  : "PANIC sent, but the CLI reported: " + res.error, res.ok ? "warn" : "error")
      root.refresh() } }

  // job = { args, key, ok: string|function(data), onOk(data), onFail(res), long, inDemo, silent, busyText }
  function run(args, job) {
    job = job || {}
    job.args = args
    if (demo && !job.inDemo) { notify("Demo mode: nothing was sent to the devices (" + args.slice(0, 2).join(" ") + ")", "info"); if (job.onFail) job.onFail({ ok: false, error: "demo" }); return }
    if (job.key) setBusy(job.key, true)
    if (job.busyText) notify(job.busyText, "busy")
    if (job.long) {
      if (longCall.running) { if (job.key) setBusy(job.key, false); notify("Another long task is running — wait or press PANIC", "warn"); return }
      longCall.start([cli()].concat(args).concat(["--json"]), job)
      return
    }
    queue = queue.concat([job])
    pump()
  }
  function pump() {
    if (quickCall.running || !queue.length) return
    var job = queue[0]
    queue = queue.slice(1)
    quickCall.start([cli()].concat(job.args).concat(["--json"]), job)
  }
  function finishJob(res, job) {
    if (!job) return
    if (job.key) setBusy(job.key, false)
    if (["pedal", "tone", "preset"].indexOf(job.args[0]) >= 0) pedalDirty = true
    if (res.ok) {
      if (job.onOk) job.onOk(res.data)
      var text = typeof job.ok === "function" ? job.ok(res.data) : job.ok
      if (text) notify(text, "ok")
      else if (!job.silent && messageKind === "busy") message = ""
    } else {
      if (job.onFail) job.onFail(res)
      notify((res.cancelled ? "Cancelled: " : (job.failPrefix || "Failed: ")) + res.error, res.cancelled ? "warn" : "error")
    }
    refresh()
  }

  function panic() {
    armed = ""
    queue = []
    pending = ({})
    setTimer.stop()
    overlay = ({})
    pendingVolume = null
    if (demo) { notify("Demo mode: PANIC would stop monitoring, playback and every test", "warn"); return }
    panicCall.start([cli(), "panic", "--json"])
    notify("PANIC: stopping everything…", "busy")
  }

  // ------------------------------------------------------------------ monitoring
  function toggleMonitor() {
    var on = monitoring
    run([on ? "stop" : "start"], { key: "monitor",
      ok: on ? "Monitoring stopped (faded out)" : function(d) { return "Monitoring on — started muted, ramping to " + volume + "% (cap " + volumeCap + "%)" } })
  }
  function setVolume(v) {
    v = Math.round(L.clamp(v, 0, volumeCap))
    if (v === Math.round(volume)) return
    pendingVolume = v
    volTimer.restart()
  }
  Timer {
    id: volTimer; interval: 180
    onTriggered: {
      var v = root.pendingVolume
      if (v === null) return
      root.run(["volume", String(v)], { key: "volume", silent: true,
        onOk: function(d) { root.pendingVolume = null; if (d && d.note) root.notify(d.note, "warn") },
        onFail: function() { root.pendingVolume = null } })
    }
  }

  // ------------------------------------------------------------------ pedal (writes bound to their slot)
  Timer { id: setTimer; interval: 140; onTriggered: root.flushPending() }
  function setParam(key, value, forSlot) {
    var s = forSlot || slot
    overlay = L.overlaySet(overlay, s, key, value)
    pending = L.addPending(pending, s, key, value)
    setTimer.restart()
  }
  function flushPending() {
    setTimer.stop()
    var batches = L.takePending(pending)
    pending = ({})
    batches.forEach(function(b) {
      root.run(b.args, { key: "pedal:" + b.slot, silent: true,
        onOk: function() { root.overlay = L.overlayDrop(root.overlay, b.slot, b.values) },
        onFail: function() { root.overlay = L.overlayDrop(root.overlay, b.slot, b.values) },   // revert
        failPrefix: "Slot " + b.slot + " not changed: " })
    })
  }
  function toggleSection(key) { if (key) setParam(key, values(slot)[key] > 0 ? 0 : 1) }
  function selectSlot(s) {
    if (s === slot) return
    flushPending()                            // edits made on the old slot go to the old slot
    run(["preset", "select", s], { key: "slot", ok: "Editing slot " + s + " (the pedal's footswitch still chooses what plays)" })
  }
  function renameSlot(s, name) { run(["preset", "rename", s, "--name", name], { key: "rename", ok: "Slot " + s + " renamed", inDemo: false }) }
  function backupPedal() { run(["pedal", "backup", "--label", "ui"], { key: "backup", long: true, busyText: "Reading presets and all 8 IR slots (≈20 s, read-only)…",
                                                                    ok: function(d) { return "Backup saved: " + d.backup.split("/").pop() } }) }
  function savePedal() {
    if (armed !== "save") { armed = "save"; armTimer.restart(); notify("Press Save again to store the values shown in Guitar Studio into the pedal (a backup is taken first)", "warn"); return }
    armed = ""
    flushPending()
    run(["pedal", "save", "--yes"], { key: "save", long: true, busyText: "Backing up, then writing presets…", ok: "Saved to the pedal (read back and verified)" })
  }
  Timer { id: armTimer; interval: 6000; onTriggered: root.armed = "" }
  function arm(key, text) {
    if (armed === key) { armed = ""; return true }
    armed = key; armTimer.restart(); notify(text, "warn"); return false
  }

  // IRs
  function loadIrs() { if (demo) { irs = extras.irs || []; return } run(["pedal", "ir", "list"], { key: "irs", long: true, busyText: "Reading the 8 IR slots (≈20 s, read-only)…", onOk: function(d) { root.irs = d }, ok: "IR slots read" }) }
  function exportIrs(dest) { run(["pedal", "ir", "export", "--dest", dest], { key: "irexport", long: true, busyText: "Exporting IRs…", ok: function(d) { return d.exported.length + " IR(s) exported to " + dest } }) }
  function previewIr(file, slotN) { run(["pedal", "ir", "import", file, "--slot", String(slotN)], { key: "irpreview", long: true, busyText: "Analysing " + file + " (dry run, nothing written)…",
                                                                                                 onOk: function(d) { d.file = file; root.irPreview = d }, ok: "Dry run ready — review, then confirm" }) }
  function writeIr() {
    if (!irPreview) return
    if (!arm("ir", "Press Write again: all 8 IR slots are backed up, then slot " + irPreview.slot + " is erased and written")) return
    var p = irPreview
    run(["pedal", "ir", "import", p.file || "", "--slot", String(p.slot), "--yes"], { key: "irwrite", long: true, busyText: "Backing up IRs and writing slot " + p.slot + "…",
                                                                                     onOk: function() { root.irPreview = null; root.irs = null }, ok: "IR written and verified" })
  }

  // ------------------------------------------------------------------ tones
  function applyTone(id) { run(["tone", "apply", id], { key: "tone", ok: "Tone applied to slot " + slot + " (live, not saved) — Undo restores" }) }
  function undoTone() { run(["tone", "undo"], { key: "tone", ok: "Previous values restored" }) }
  function favTone(tn) { run(tn.favorite ? ["tone", "fav", tn.id, "--off"] : ["tone", "fav", tn.id], { key: "fav", silent: true }) }
  function generateTone(text) { if (!text.trim()) return; run(["tone", "generate", text.trim()], { key: "generate", long: true, busyText: "Designing a tone for “" + text.trim() + "”…", onOk: function(d) { root.generated = d } }) }
  function applyGenerated() { if (generated) run(["tone", "generate", generated.request, "--apply"], { key: "tone", ok: "Applied (live, not saved) — Undo restores" }) }
  function saveGenerated() { if (generated) run(["tone", "generate", generated.request, "--save", generated.request], { key: "generate", ok: "Saved to the library" }) }

  // ------------------------------------------------------------------ practice
  function toggleRecord() { run(["record", recording ? "stop" : "start"], { key: "record", ok: function(d) { return recording ? "Saved " + String(d.file || "").split("/").pop() + " (" + (d.seconds || 0) + " s)" : "Recording the guitar input" } }) }
  function metronome(on, bpm) { run(on ? ["metronome", "start", "--bpm", String(bpm)] : ["metronome", "stop"], { key: "metro", ok: on ? "Metronome " + bpm + " BPM (capped volume)" : "Metronome stopped" }) }
  function backingPlay(file) { run(["backing", "play", file], { key: "backing", ok: "Playing " + file.split("/").pop() + " (capped volume)" }) }
  function backingStop() { run(["backing", "stop"], { key: "backing", ok: "Backing track stopped" }) }
  function backingVolume(v) { run(["backing", "volume", String(Math.round(v))], { key: "backingvol", silent: true }) }
  function loadBacking() { if (demo) { backingFiles = extras.backing; return } run(["backing", "list"], { key: "backinglist", silent: true, onOk: function(d) { root.backingFiles = d } }) }

  // ------------------------------------------------------------------ Linux FX
  function fxToggle(name, on) { run(["fx", on ? "on" : "off", name], { key: "fx:" + name, ok: name + (on ? " on" : " off") + (monitoring ? " — applies when monitoring restarts" : "") }) }
  property var fxOverlay: ({})
  property var fxPending: ({})
  function fxSet(name, key, uiValue) {
    fxOverlay = L.addPending(fxOverlay, name, key, L.fxBackendValue(name, key, uiValue))
    fxPending = L.addPending(fxPending, name, key, L.fxBackendValue(name, key, uiValue))
    fxTimer.restart()
  }
  Timer {
    id: fxTimer; interval: 250
    onTriggered: {
      var p = root.fxPending
      root.fxPending = ({})
      Object.keys(p).forEach(function(name) {
        var vals = p[name]
        root.run(["fx", "set", name].concat(Object.keys(vals).map(function(k) { return k + "=" + vals[k] })),
                 { key: "fx:" + name, silent: true,
                   onOk: function() { root.fxOverlay = L.overlayDrop(root.fxOverlay, name, vals) },
                   onFail: function() { root.fxOverlay = L.overlayDrop(root.fxOverlay, name, vals) } })
      })
    }
  }

  // ------------------------------------------------------------------ JBL
  function setTransport(m) {
    pendingTransport = m
    run(["jbl", "connect", m], { key: "transport",
      onOk: function() { root.pendingTransport = "" }, onFail: function() { root.pendingTransport = "" },
      ok: function(d) {
        if (d.monitor === "move not confirmed") return "Requested " + L.transportName(m) + ", but PipeWire does not confirm the move yet"
        return "Output: " + L.transportName(m) + (d.selected ? " → " + L.transportName(d.selected) : "") + (d.monitor === "moved" ? " (ramped switch, confirmed)" : d.monitor ? " — " + d.monitor : "") } })
  }
  function setProfile(k) {
    pendingProfile = k
    run(["jbl", "profile", k], { key: "profile", onOk: function() { root.pendingProfile = "" }, onFail: function() { root.pendingProfile = "" },
                                ok: "Profile " + k + (monitoring ? " — applies on the next monitoring start" : "") })
  }
  function loadCodecs() { if (demo) { codecInfo = extras.codecs; return } run(["jbl", "codecs"], { key: "codecs", long: true, silent: true, onOk: function(d) { root.codecInfo = d } }) }
  function labText(r) {
    return (r.aborted ? "Stopped: " + r.aborted + ". " : "") + "Latency " + L.transportName(r.transport) + (r.codec ? " " + r.codec.toUpperCase() : "")
           + ": " + L.latText(r.latency_ms) + (r.verdict ? " — " + r.verdict.text : "")
  }
  function measure(target) {
    if (!arm("measure", "Press Measure again: short, quiet test bursts will play through the JBL while the Fifine listens. PANIC stops them.")) return
    run(["jbl", "latency", "--measure", "--yes"].concat(target ? ["--target", target] : []),
        { key: "lab", long: true, busyText: "Measuring latency… (≈8 s, low volume)", ok: function(d) { return root.labText(d) } })
  }
  function benchmark() {
    if (!arm("bench", "Press again: the same quiet test runs on USB-C and on Bluetooth")) return
    run(["jbl", "benchmark", "--yes"], { key: "lab", long: true, busyText: "Benchmarking USB-C vs Bluetooth…",
      ok: function(d) { return ["usb", "bluetooth"].map(function(k) { var x = d.results[k]; return L.transportName(k) + ": " + (!x || !x.available ? "n/a" : L.latText(x.latency_ms)) }).join(" · ") } })
  }
  function optimize() {
    if (!arm("optimize", "Press again: every offered codec × profile is measured with quiet bursts (1–2 min)")) return
    run(["jbl", "optimize", "--yes"], { key: "lab", long: true, busyText: "Optimizing Bluetooth… (1–2 min, low volume)",
      ok: function(d) { return d.aborted ? "Optimization stopped: " + d.aborted : d.best ? "Fastest stable: " + d.best.codec.toUpperCase() + " @ " + d.best.quantum + " — " + L.latText(d.best.latency_ms) : "No stable Bluetooth setting — use USB-C for live guitar" } })
  }
  function restoreDefaults() { if (arm("restore", "Press again to restore JBL transport, profile and codec defaults")) run(["jbl", "restore-defaults"], { key: "restore", ok: "JBL settings restored to defaults" }) }

  // ------------------------------------------------------------------ settings / dev
  function setConfig(key, value, okText) { run(["config", key, typeof value === "string" ? value : JSON.stringify(value)], { key: "cfg:" + key, inDemo: true, ok: okText || "" }) }
  function setTheme(m) { setConfig("ui_theme", m, m === "studio" ? "Studio theme (purple)" : "Following the Omarchy theme") }
  function setDemo(s) { irs = null; codecInfo = null; backingFiles = null; setConfig("demo_mode", s ? s : "null", s ? "Demo mode: " + s + " — labelled, no hardware actions" : "Demo mode off — showing real devices") }
  function labelType(n, text) { run(["pedal", "label-type", String(n), text], { key: "label", ok: "Amp model " + n + " labelled “" + text + "”" }) }
  function loadDev() {
    run(["diagnose"], { key: "dev", inDemo: false, silent: true, onOk: function(d) { root.dev = d } })
    run(["midi", "history", "-n", "60"], { key: "hist", silent: true, onOk: function(d) { root.history = (d || []).reverse() } })
  }

  // ------------------------------------------------------------------ studio window
  function openStudio(tab) {
    if (tab !== undefined && tab !== null) studioTab = Math.max(0, Math.min(views.length - 1, tab))
    studioOpen = true
    root.close()
    onView(studioTab)
  }
  function onView(i) {
    if (i === 3 && !codecInfo) loadCodecs()
    if (i === 2 && !backingFiles) loadBacking()
    if (i === 5) loadDev()
  }

  IpcHandler {
    target: "pa1loh.guitar-studio"
    function open(): void { root.open() }
    function close(): void { root.close() }
    function toggle(): void { root.toggle() }
    function panic(): void { root.panic() }
    function studio(): void { root.openStudio(null) }
    function showTab(index: int): void { root.openStudio(index) }
    function closeStudio(): void { root.studioOpen = false }
  }

  // ------------------------------------------------------------------ bar button
  implicitWidth: (button.slotSize || Style.bar.iconSlot) + Style.space(16)
  implicitHeight: button.implicitHeight

  BarIconButton {
    id: button
    anchors.centerIn: parent
    bar: root.bar
    text: theme.icon("guitar")
    dimmed: !root.pedalOn && !root.monitoring
    tooltipText: "Guitar Studio" + (root.demo ? " (demo)" : "") + " · pedal " + (root.pedalOn ? "connected" : "not connected")
                 + (root.monitoring ? " · monitoring " + Math.round(root.volume) + "%" : "") + "\nRight-click: Studio window"
    onPressed: function(b) { if (b === Qt.RightButton) root.openStudio(null); else root.toggle() }
  }

  // ------------------------------------------------------------------ Quick Panel (bar popup)
  KeyboardPanel {
    id: panel
    anchorItem: button
    owner: root
    bar: root.bar
    open: root.opened
    focusTarget: keys
    contentWidth: panel.fittedContentWidth(Style.space(430))
    contentHeight: panel.fittedContentHeight(quickView.implicitHeight + Style.space(4), Style.space(760))

    PanelKeyCatcher {
      id: keys
      anchors.fill: parent
      onCloseRequested: root.close()
      onMoveRequested: function(dx, dy) { if (dx) root.setVolume(root.volume + dx * 2) }
      onActivateRequested: root.toggleMonitor()
      onTextKey: function(t, mods) {
        if (t === "p" || t === "P") root.panic()
        else if (t === "a" || t === "b" || t === "c") root.selectSlot(t.toUpperCase())
        else if (t === "s" || t === "S") root.openStudio(null)
        else if (t === "u") root.setTransport("usb")
        else if (t === "l") root.setTransport("bluetooth")
        else if (t === "o") root.setTransport("auto")
        else if (t === "+" || t === "=") root.setVolume(root.volume + 2)
        else if (t === "-") root.setVolume(root.volume - 2)
        else if (t === "r") root.refresh()
      }
    }
    QuickPanelView {
      id: quickView
      anchors.fill: parent
      app: root
      t: theme
    }
  }

  // ------------------------------------------------------------------ Studio window (native Quickshell window)
  LazyLoader {
    active: root.studioOpen
    FloatingWindow {
      id: win
      title: "Guitar Studio"
      color: theme.bg
      implicitWidth: 1320
      implicitHeight: 860
      minimumSize: Qt.size(980, 640)
      visible: true
      onVisibleChanged: if (!visible) root.studioOpen = false
      StudioShell {
        anchors.fill: parent
        app: root
        t: theme
        onCloseRequested: root.studioOpen = false
      }
    }
  }
}
