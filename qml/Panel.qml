import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Omarchy Guitar Studio — bar widget + keyboard-first panel.
// Every action goes through the `guitar-studio` CLI; this file holds no hardware logic.
Panel {
  id: root
  moduleName: "pa1loh.guitar-studio"
  ipcTarget: "pa1loh.guitar-studio"
  manageIpc: false

  readonly property color foreground: bar ? bar.foreground : Commons.Color.foreground
  readonly property color accent: bar ? bar.accent : Commons.Color.accent
  readonly property color urgent: bar && bar.urgent ? bar.urgent : (Commons.Color.urgent || "#f85149")
  readonly property color dim: Qt.darker(foreground, 1.55)
  readonly property string fontFamily: bar ? bar.fontFamily : Style.font.family
  readonly property color okColor: "#3fb950"

  readonly property var tabs: ["Dashboard", "Pedal", "Tones", "Dev", "JBL"]
  property int tab: 0
  property var st: null            // ui-state snapshot
  property var level: null         // meter line
  property var tuner: null         // tuner line
  property bool tunerOn: false
  property string message: ""
  property bool busy: false
  property int paramCursor: 0
  property int toneCursor: 0
  property string toneQuery: ""
  property var generated: null
  property var dev: null
  property var history: []
  property bool confirmSave: false
  property var pendingSet: ({})
  property var codecInfo: null      // jbl codecs (loaded on demand on the JBL tab)
  property string armed: ""         // two-press confirmation for actions that play test bursts
  readonly property var tr: st ? st.transport : null
  readonly property var profileKeys: ["ultra", "performance", "balanced", "hq"]
  readonly property var profileNames: ({ "ultra": "Ultra", "performance": "Perf", "balanced": "Balanced", "hq": "HQ" })

  readonly property bool pedalOn: !!(st && st.pedal && st.pedal.connected)
  readonly property bool monitoring: !!(st && st.monitor && st.monitor.running)
  readonly property var variant: st && st.pedal ? st.pedal.variant : null
  readonly property string slot: st && st.config ? (st.config.slot || "A") : "A"
  readonly property var live: st && st.pedal && st.pedal.live ? st.pedal.live[slot] : null
  readonly property var params: variant ? variant.params : []
  readonly property var tones: {
    var all = st && st.tones ? st.tones : []
    var q = toneQuery.toLowerCase().trim()
    if (!q) return all
    return all.filter(function(t) {
      return (t.name + " " + t.artist + " " + t.song + " " + t.genre + " " + t.tags.join(" ")).toLowerCase().indexOf(q) >= 0
    })
  }

  function alpha(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }
  function cli() { return Qt.resolvedUrl("../bin/guitar-studio").toString().replace("file://", "") }
  function glyph(cp) { return String.fromCodePoint(cp) }

  // ------------------------------------------------------------------ state polling
  Process {
    id: stateProc
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        try { var s = JSON.parse(String(text || "").trim()); if (s && s.version) root.st = s }
        catch (e) { console.warn("guitar-studio", "bad ui-state", e) }
      }
    }
  }
  function refresh() {
    if (stateProc.running) return
    stateProc.command = root.opened ? [root.cli(), "ui-state", "--pedal", "--tones"] : [root.cli(), "ui-state"]
    stateProc.running = true
  }
  Timer {
    interval: root.opened ? 2500 : 15000
    running: true; repeat: true; triggeredOnStart: true
    onTriggered: root.refresh()
  }
  onOpenedChanged: { if (opened) { refresh(); if (tab === 3) loadDev() } else { tunerOn = false; confirmSave = false } }

  // ------------------------------------------------------------------ meter / tuner streams
  Process {
    id: meterProc
    command: [root.cli(), "meter"]
    running: root.opened && root.tab === 0 && !root.tunerOn && (root.pedalOn || root.monitoring)
    stdout: SplitParser { onRead: function(line) { try { root.level = JSON.parse(line) } catch (e) {} } }
    onRunningChanged: if (!running) root.level = null
  }
  Process {
    id: tunerProc
    command: [root.cli(), "tuner"]
    running: root.opened && root.tunerOn
    stdout: SplitParser { onRead: function(line) { try { var t = JSON.parse(line); root.tuner = t } catch (e) {} } }
  }

  // ------------------------------------------------------------------ actions
  Process {
    id: actionProc
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        root.busy = false
        try {
          var r = JSON.parse(String(text || "").trim())
          if (r && r.ok === false) root.message = r.error
          else if (r && r.note) root.message = r.note
          else if (actionProc.okText) root.message = actionProc.okText
          if (r && r.pedal && r.request) root.generated = r
          if (r && r.kind === "ogs-latency/1")
            root.message = (r.incident ? r.incident + " " : "") + "Latency " + (r.transport || "") + " " + (r.codec || "") + ": " + root.latText(r.latency_ms)
                           + (r.verdict ? " — " + r.verdict.text : "")
          if (r && r.runs) root.message = r.aborted ? "Optimization stopped: " + r.aborted
                           : r.best ? "Best stable: " + r.best.codec.toUpperCase() + " @ " + r.best.quantum + " (" + root.latText(r.best.latency_ms) + ") — " + r.verdict.text
                           : "No stable Bluetooth setting found — use USB-C for live guitar"
          if (r && r.results && r.quantum) root.message = ["usb", "bluetooth"].map(function(k) {
                             var x = r.results[k]; return k + ": " + (!x || !x.available ? "n/a" : root.latText(x.latency_ms)) }).join(" · ")
        } catch (e) { }
        root.refresh()
      }
    }
    property string okText: ""
  }
  function run(args, okText) {
    if (actionProc.running) { root.message = "Busy…"; return }
    root.busy = true
    actionProc.okText = okText || ""
    actionProc.command = [root.cli()].concat(args).concat(["--json"])
    actionProc.running = true
  }
  Process { id: panicProc; command: [root.cli(), "panic", "--json"]; onExited: root.refresh() }
  function panic() { panicProc.running = true; root.message = "PANIC: all audio from Guitar Studio stopped" }

  function toggleMonitor() { run([root.monitoring ? "stop" : "start"], root.monitoring ? "Monitoring stopped" : "Monitoring started (muted, ramping)") }
  function nudgeVolume(d) {
    var v = Math.max(0, Math.min(st.config.volume_cap, Math.round((st.config.volume || 0) + d)))
    run(["volume", String(v)], "Volume " + v + "%")
  }
  function selectSlot(s) { run(["preset", "select", s], "Editing slot " + s) }

  // Debounced live parameter writes (latest value wins).
  Timer {
    id: setTimer
    interval: 140
    onTriggered: {
      var pairs = []
      for (var k in root.pendingSet) pairs.push(k + "=" + root.pendingSet[k])
      if (!pairs.length) return
      if (actionProc.running) { restart(); return }
      root.pendingSet = ({})
      root.run(["pedal", "set", "--slot", root.slot].concat(pairs))
    }
  }
  function setParam(key, value) {
    var p = root.pendingSet; p[key] = value; root.pendingSet = p
    if (root.st && root.st.pedal && root.st.pedal.live) {  // optimistic UI
      var s = root.st; s.pedal.live[root.slot][key] = value; root.st = s; root.stChanged()
    }
    setTimer.restart()
  }
  function adjustSelected(dir) {
    if (!params.length || !live) return
    var p = params[Math.max(0, Math.min(params.length - 1, paramCursor))]
    var step = p.max > 40 ? 4 : 1
    setParam(p.key, Math.max(0, Math.min(p.max, (live[p.key] || 0) + dir * step)))
  }

  Process {
    id: devProc
    command: [root.cli(), "diagnose", "--json"]
    stdout: StdioCollector { waitForEnd: true; onStreamFinished: { try { root.dev = JSON.parse(String(text || "").trim()) } catch (e) {} } }
  }
  Process {
    id: histProc
    command: [root.cli(), "midi", "history", "-n", "60", "--json"]
    stdout: StdioCollector { waitForEnd: true; onStreamFinished: { try { root.history = JSON.parse(String(text || "").trim()).reverse() } catch (e) {} } }
  }
  function loadDev() { if (!devProc.running) devProc.running = true; if (!histProc.running) histProc.running = true }
  function onTab(i) { if (i === 3) loadDev(); if (i === 4) loadCodecs() }

  // ------------------------------------------------------------------ JBL transport / latency lab
  Process {
    id: codecProc
    command: [root.cli(), "jbl", "codecs", "--json"]
    stdout: StdioCollector { waitForEnd: true; onStreamFinished: { try { root.codecInfo = JSON.parse(String(text || "").trim()) } catch (e) {} } }
  }
  function loadCodecs() { if (!codecProc.running) codecProc.running = true }
  function setTransport(m) { run(["jbl", "connect", m], "Output: " + m + (root.monitoring ? " (ramped switch)" : " (applies on start)")) }
  function cycleTransport() {
    var modes = ["usb", "bluetooth", "auto"]
    var cur = root.tr ? modes.indexOf(root.tr.preference) : 2
    setTransport(modes[(cur + 1) % 3])
  }
  function setProfile(k) { run(["jbl", "profile", k], "Profile " + k + (root.monitoring ? " (next start)" : "")) }
  function stepProfile(d) {
    var i = root.profileKeys.indexOf(root.st ? root.st.profile : "balanced")
    setProfile(root.profileKeys[Math.max(0, Math.min(3, i + d))])
  }
  // Actions that play sound need a second press (opt-in, low volume).
  function armed2(key, args, text) {
    if (root.armed !== key) {
      root.armed = key
      root.message = "Press again to play short test bursts at low volume through the JBL (the Fifine listens). p stops everything."
      return
    }
    root.armed = ""
    root.message = text
    run(args, "")
  }
  Timer { interval: 6000; running: root.armed !== ""; onTriggered: { root.armed = ""; root.message = "" } }
  function measure() { armed2("measure", ["jbl", "latency", "--measure", "--yes"], "Measuring latency… (about 6 s)") }
  function optimize() { armed2("optimize", ["jbl", "optimize", "--yes"], "Optimizing Bluetooth… (about 1–2 min, low volume)") }
  function benchmark() { armed2("bench", ["jbl", "benchmark", "--yes"], "Benchmarking USB-C vs Bluetooth…") }
  function latText(l) {
    if (!l) return "no valid detection"
    return "median " + l.median + " ms · p95 " + l.p95 + " · jitter " + l.jitter_std + " ms (n=" + l.n + ")"
  }

  IpcHandler {
    target: "pa1loh.guitar-studio"
    function open(): void { root.open() }
    function close(): void { root.close() }
    function toggle(): void { root.toggle() }
    function panic(): void { root.panic() }
    function showTab(index: int): void { root.tab = Math.max(0, Math.min(4, index)); root.open(); root.onTab(root.tab) }
  }

  // ------------------------------------------------------------------ bar button
  implicitWidth: (button.slotSize || Style.bar.iconSlot) + Style.space(16)
  implicitHeight: button.implicitHeight

  BarIconButton {
    id: button
    anchors.centerIn: parent
    bar: root.bar
    text: root.glyph(0xF02C4)
    dimmed: !root.pedalOn && !root.monitoring
    tooltipText: "Guitar Studio · pedal " + (root.pedalOn ? "connected" : "not connected")
                 + (root.monitoring ? " · monitoring " + root.st.monitor.volume + "%" : "")
    onPressed: function(b) { if (b === Qt.RightButton) root.refresh(); else root.toggle() }
  }

  // ------------------------------------------------------------------ panel
  KeyboardPanel {
    id: panel
    anchorItem: button
    owner: root
    bar: root.bar
    open: root.opened
    focusTarget: keys
    contentWidth: panel.fittedContentWidth(Style.space(500))
    contentHeight: panel.fittedContentHeight(Style.space(720), Style.space(820))

    PanelKeyCatcher {
      id: keys
      anchors.fill: parent
      onCloseRequested: root.close()
      onTabRequested: function(d) { root.tab = (root.tab + d + root.tabs.length) % root.tabs.length; root.onTab(root.tab) }
      onMoveRequested: function(dx, dy) {
        if (root.tab === 1) {
          if (dy) root.paramCursor = Math.max(0, Math.min(root.params.length - 1, root.paramCursor + dy))
          if (dx) root.adjustSelected(dx)
        } else if (root.tab === 2) {
          if (dy) root.toneCursor = Math.max(0, Math.min(root.tones.length - 1, root.toneCursor + dy))
        } else if (root.tab === 0 && dx) root.nudgeVolume(dx * 2)
        else if (root.tab === 4 && dx) root.stepProfile(dx)
      }
      onActivateRequested: {
        if (root.tab === 0 || root.tab === 4) root.toggleMonitor()
        else if (root.tab === 1 && root.params.length) {
          var p = root.params[root.paramCursor]
          if (p.kind === "switch") root.setParam(p.key, root.live[p.key] > 0 ? 0 : 1)
        } else if (root.tab === 2 && root.tones.length) root.run(["tone", "apply", root.tones[root.toneCursor].id], "Applied (volatile) — u to undo")
      }
      onTextKey: function(t, mods) {
        if (t >= "1" && t <= "5") { root.tab = parseInt(t) - 1; root.onTab(root.tab); return }
        if (root.tab === 4) {
          if (t === "c") { root.cycleTransport(); return }
          if (t === "m") { root.measure(); return }
          if (t === "o") { root.optimize(); return }
          if (t === "b") { root.benchmark(); return }
        }
        if (t === "p" || t === "P") { root.armed = ""; root.panic(); return }
        if (t === "r") { root.refresh(); root.onTab(root.tab); return }
        if (t === "+" || t === "=") { root.nudgeVolume(2); return }
        if (t === "-") { root.nudgeVolume(-2); return }
        if (t === "t") { root.tunerOn = !root.tunerOn; root.tab = 0; return }
        if ((t === "a" || t === "b" || t === "c") && root.tab <= 1) { root.selectSlot(t.toUpperCase()); return }
        if (t === "u") { root.run(["tone", "undo"], "Previous tone restored"); return }
        if (t === "B") { root.run(["pedal", "backup"], "Backup saved"); return }
        if (t === "S" && root.tab === 1) {
          if (!root.confirmSave) { root.confirmSave = true; root.message = "Press S again to store live values in the pedal (a backup is taken first)" }
          else { root.confirmSave = false; root.run(["pedal", "save", "--yes"], "Saved to pedal") }
          return
        }
        if (root.tab === 2) {
          if (t === "/") { searchField.forceActiveFocus(); return }
          if (t === "g") { genField.forceActiveFocus(); return }
          if (t === "f" && root.tones.length) { var tn = root.tones[root.toneCursor]; root.run(tn.favorite ? ["tone", "fav", tn.id, "--off"] : ["tone", "fav", tn.id]); return }
          if (t === "s" && root.generated) { root.run(["tone", "generate", root.generated.request, "--save", root.generated.request], "Saved to library"); return }
          if (t === "A" && root.generated) { root.run(["tone", "generate", root.generated.request, "--apply"], "Applied (volatile) — u to undo"); return }
        }
      }
    }

    component Txt: Text {
      textFormat: Text.PlainText
      color: root.foreground
      font.family: root.fontFamily
      font.pixelSize: Style.space(13)
    }
    component Chip: Rectangle {
      id: chip
      property string label: ""
      property bool on: false
      property bool danger: false
      signal clicked()
      implicitWidth: Math.max(Style.space(40), ct.implicitWidth + Style.space(18))
      implicitHeight: Style.space(30)
      radius: Style.space(7)
      color: danger ? root.alpha(root.urgent, ma.containsMouse ? 0.5 : 0.3)
           : on ? root.alpha(root.accent, 0.32)
           : root.alpha(root.foreground, ma.containsMouse ? 0.16 : 0.08)
      Txt { id: ct; anchors.centerIn: parent; text: chip.label; font.bold: chip.on || chip.danger }
      MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; onClicked: chip.clicked() }
    }
    component Dot: Rectangle {
      property bool ok: false
      width: Style.space(9); height: width; radius: width / 2
      color: ok ? root.okColor : root.alpha(root.foreground, 0.3)
    }
    component Section: Rectangle {
      default property alias content: inner.data
      Layout.fillWidth: true
      implicitHeight: inner.implicitHeight + Style.space(20)
      radius: Style.space(10)
      color: root.alpha(root.foreground, 0.05)
      ColumnLayout { id: inner; anchors.fill: parent; anchors.margins: Style.space(10); spacing: Style.space(8) }
    }
    component Row2: RowLayout {
      property string k: ""
      property string v: ""
      Layout.fillWidth: true
      Txt { text: k; color: root.dim; Layout.preferredWidth: Style.space(150) }
      Txt { text: v; Layout.fillWidth: true; elide: Text.ElideRight }
    }

    ColumnLayout {
      anchors.fill: parent
      anchors.margins: Style.space(12)
      spacing: Style.space(10)

      // header: tabs + panic
      RowLayout {
        Layout.fillWidth: true
        spacing: Style.space(6)
        Repeater {
          model: root.tabs
          delegate: Chip {
            label: (index + 1) + " " + modelData
            on: root.tab === index
            onClicked: { root.tab = index; root.onTab(index) }
          }
        }
        Item { Layout.fillWidth: true }
        Chip { label: "PANIC"; danger: true; onClicked: root.panic() }
      }

      Txt {
        visible: root.message !== ""
        text: root.message
        color: root.accent
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
      }

      StackLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        currentIndex: root.tab

        // ============================================================ DASHBOARD
        Flickable {
          contentHeight: dash.implicitHeight
          clip: true
          ColumnLayout {
            id: dash
            width: parent.width
            spacing: Style.space(10)

            Section {
              RowLayout {
                Dot { ok: root.pedalOn }
                Txt { text: "Cube Baby"; font.bold: true }
                Txt {
                  Layout.fillWidth: true
                  color: root.dim
                  text: !root.st ? "…" : !root.pedalOn ? "not connected (USB 301a:5555)"
                        : (root.st.pedal.error ? root.st.pedal.error
                           : (root.variant ? root.variant.name : "unknown variant (read-only)") + (root.st.pedal.mock ? " · simulated" : "")
                             + " · chip " + (root.st.pedal.chip_id || "?"))
                  elide: Text.ElideRight
                }
              }
              RowLayout {
                Dot { ok: !!(root.st && root.st.jbl && root.st.jbl.mode !== "not-connected") }
                Txt { text: "JBL Boombox 4"; font.bold: true }
                Txt {
                  Layout.fillWidth: true
                  color: root.dim
                  text: (!root.st ? "…" : root.st.jbl.mode === "usb-audio" ? "USB-C audio · fw " + root.st.jbl.usb.usb_revision + " · safe mode"
                        : root.st.jbl.mode === "bluetooth" ? "Bluetooth" + (root.tr && root.tr.available.bluetooth && root.tr.available.bluetooth.codec ? " " + root.tr.available.bluetooth.codec.toUpperCase() : "")
                                                             + (root.st.jbl.bluetooth.battery !== null ? " · battery " + root.st.jbl.bluetooth.battery + "%" : "")
                        : "not connected") + (root.tr ? " · pref " + root.tr.preference : "")
                }
              }
            }

            Section {
              RowLayout {
                Txt { text: "Monitoring"; font.bold: true; Layout.fillWidth: true }
                Txt { text: root.monitoring ? (root.st.monitor.phase || "running") : "off"; color: root.monitoring ? root.okColor : root.dim }
                Chip { label: root.monitoring ? "Stop (space)" : "Start (space)"; on: root.monitoring; onClicked: root.toggleMonitor() }
              }
              Row2 { k: "Input"; v: root.monitoring ? root.st.monitor.input : (root.st && (root.st.config.input || root.st.auto_input) || "none (connect the Cube Baby)") }
              Row2 {
                k: "Output"
                v: root.monitoring && root.tr && root.tr.active && root.tr.active.linked_to.length
                   ? root.tr.active.linked_to.map(function(n) { return n.description + (n.transport ? " · " + n.transport : "") + (n.codec ? " " + n.codec.toUpperCase() : "") }).join(" + ")
                   : (root.tr && root.tr.selected.sink ? root.tr.selected.sink.description + " · " + root.tr.selected.transport
                      : (root.st && (root.st.config.output || root.st.auto_output) || "default sink"))
              }
              Row2 {
                k: "Latency"
                v: !root.st ? "" : "requested " + root.st.config.latency + " frames (" + (root.st.config.latency / 48).toFixed(2) + " ms)"
                   + (root.monitoring && root.st.monitor.measured_latency && root.st.monitor.measured_latency.quantum
                      ? " · measured quantum " + root.st.monitor.measured_latency.quantum + " @ " + root.st.monitor.measured_latency.rate + " Hz ("
                        + root.st.monitor.measured_latency.ms + " ms)" : " · measured: start monitoring")
              }
              Row2 { visible: root.monitoring && root.st.monitor.fx && root.st.monitor.fx.length > 0; k: "Linux FX"; v: root.monitoring && root.st.monitor.fx ? root.st.monitor.fx.join(" → ") : "" }
              RowLayout {
                Layout.fillWidth: true
                Txt { text: "Volume"; color: root.dim; Layout.preferredWidth: Style.space(150) }
                PanelSlider {
                  Layout.fillWidth: true
                  bar: root.bar
                  minimum: 0
                  maximum: root.st ? root.st.config.volume_cap : 20
                  step: 1
                  integer: true
                  value: root.st ? root.st.config.volume : 0
                  onReleased: function(v) { root.run(["volume", String(Math.round(v))], "Volume " + Math.round(v) + "%") }
                }
                Txt { text: (root.st ? root.st.config.volume : 0) + "% / cap " + (root.st ? root.st.config.volume_cap : 20) + "%" }
              }
            }

            Section {
              RowLayout {
                Txt { text: root.tunerOn ? "Tuner (t)" : "Input level"; font.bold: true; Layout.fillWidth: true }
                Txt {
                  visible: !root.tunerOn && !!root.level
                  text: root.level ? (root.level.peak_db + " dBFS peak · " + root.level.rms_db + " RMS") : ""
                  color: root.level && root.level.clip_hold ? root.urgent : root.dim
                }
                Chip { label: root.tunerOn ? "Meter" : "Tuner"; onClicked: root.tunerOn = !root.tunerOn }
              }
              Rectangle {
                visible: !root.tunerOn
                Layout.fillWidth: true
                implicitHeight: Style.space(14)
                radius: Style.space(4)
                color: root.alpha(root.foreground, 0.08)
                Rectangle {
                  height: parent.height
                  radius: parent.radius
                  width: parent.width * (root.level ? Math.max(0, Math.min(1, (root.level.peak_db + 60) / 60)) : 0)
                  color: root.level && root.level.clip_hold ? root.urgent : (root.level && root.level.peak_db > -6 ? "#d29922" : root.okColor)
                  Behavior on width { NumberAnimation { duration: 80 } }
                }
              }
              Txt {
                visible: !root.tunerOn && root.level && root.level.clip_hold
                text: "CLIPPING — lower the pedal VOLUME or your guitar's output"
                color: root.urgent
                font.bold: true
              }
              Txt {
                visible: !root.tunerOn && !root.level
                text: root.pedalOn || root.monitoring ? "waiting for signal…" : "connect the Cube Baby to see its level"
                color: root.dim
              }
              ColumnLayout {
                visible: root.tunerOn
                Layout.fillWidth: true
                Txt {
                  Layout.alignment: Qt.AlignHCenter
                  text: root.tuner && root.tuner.pitch ? root.tuner.pitch.note : "—"
                  font.pixelSize: Style.space(38); font.bold: true
                  color: root.tuner && root.tuner.pitch && root.tuner.pitch.in_tune ? root.okColor : root.foreground
                }
                Txt {
                  Layout.alignment: Qt.AlignHCenter
                  color: root.dim
                  text: root.tuner && root.tuner.pitch
                        ? (root.tuner.pitch.cents > 0 ? "+" : "") + root.tuner.pitch.cents + " cents · " + root.tuner.pitch.freq + " Hz · nearest string "
                          + root.tuner.pitch.string + " (" + root.tuner.pitch.string_cents + "¢)"
                        : "play a single string (standard E A D G B E)"
                }
                Rectangle {
                  Layout.fillWidth: true
                  implicitHeight: Style.space(6)
                  color: root.alpha(root.foreground, 0.08)
                  Rectangle {
                    width: Style.space(4); height: parent.height * 2; y: -parent.height / 2
                    x: parent.width / 2 + (root.tuner && root.tuner.pitch ? root.tuner.pitch.cents / 50 * parent.width / 2 : 0) - width / 2
                    color: root.accent
                  }
                }
              }
            }

            Section {
              Txt { text: "Keys"; font.bold: true }
              Txt {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                color: root.dim
                text: "space start/stop · ←/→ or +/- volume · a/b/c edit slot · t tuner · p PANIC · u undo tone · B backup · 1-5 tabs · Tab next · r refresh · Esc close"
              }
            }
          }
        }

        // ============================================================ PEDAL STUDIO
        Flickable {
          contentHeight: pedalCol.implicitHeight
          clip: true
          ColumnLayout {
            id: pedalCol
            width: parent.width
            spacing: Style.space(10)
            Txt { visible: !root.pedalOn; text: "Connect the Cube Baby by USB to edit its presets."; color: root.dim }
            Txt { visible: root.pedalOn && !root.variant; text: "Unknown variant: editing is disabled (read-only). See Dev Tools."; color: root.urgent }

            RowLayout {
              visible: !!root.variant
              spacing: Style.space(8)
              Repeater {
                model: ["A", "B", "C"]
                delegate: Rectangle {
                  implicitWidth: Style.space(70); implicitHeight: Style.space(54)
                  radius: Style.space(10)
                  color: root.slot === modelData ? root.alpha(root.accent, 0.3) : root.alpha(root.foreground, 0.06)
                  border.width: root.slot === modelData ? 2 : 0
                  border.color: root.accent
                  Txt { anchors.centerIn: parent; text: modelData; font.pixelSize: Style.space(22); font.bold: true }
                  Txt {
                    anchors.bottom: parent.bottom; anchors.horizontalCenter: parent.horizontalCenter; anchors.bottomMargin: 2
                    text: root.st && root.st.pedal && root.st.pedal.modified && root.st.pedal.modified.indexOf(modelData) >= 0 ? "edited" : ""
                    color: root.accent; font.pixelSize: Style.space(9)
                  }
                  MouseArea { anchors.fill: parent; onClicked: root.selectSlot(modelData) }
                }
              }
              Item { Layout.fillWidth: true }
              ColumnLayout {
                Chip { label: "Backup (B)"; onClicked: root.run(["pedal", "backup"], "Backup saved") }
                Chip { label: root.confirmSave ? "Confirm save (S)" : "Save to pedal (S)"; danger: root.confirmSave
                  onClicked: { if (!root.confirmSave) { root.confirmSave = true; root.message = "Click again to store live values in the pedal (a backup is taken first)" } else { root.confirmSave = false; root.run(["pedal", "save", "--yes"], "Saved to pedal") } } }
              }
            }
            Txt {
              visible: !!root.variant
              Layout.fillWidth: true
              wrapMode: Text.WordWrap
              color: root.dim
              text: "Edits are live and volatile (RAM) until you save. Slot buttons choose which preset you edit; the pedal's own switch chooses what plays."
            }

            Repeater {
              model: [{ title: "Amp / Tone", section: "amp_on" }, { title: "Cab / IR", section: "cab_on" },
                      { title: "Modulation / Delay", section: "mod_on" }, { title: "Tone section", section: "tone_on" },
                      { title: "IR", section: "ir_on" }, { title: "Ambience", section: "amb_on" }, { title: "Output", section: "" }]
              delegate: Section {
                id: sec
                readonly property var group: root.params.filter(function(p) { return p.kind !== "switch" && (p.section || "") === modelData.section })
                readonly property var sw: root.params.filter(function(p) { return p.key === modelData.section })[0]
                visible: !!root.variant && group.length > 0
                RowLayout {
                  Txt { text: modelData.title; font.bold: true; Layout.fillWidth: true }
                  Chip {
                    visible: !!sec.sw
                    label: sec.sw && root.live && root.live[sec.sw.key] > 0 ? "ON" : "OFF"
                    on: !!(sec.sw && root.live && root.live[sec.sw.key] > 0)
                    onClicked: root.setParam(sec.sw.key, root.live[sec.sw.key] > 0 ? 0 : 1)
                  }
                }
                Flow {
                  Layout.fillWidth: true
                  spacing: Style.space(6)
                  Repeater {
                    model: sec.group
                    delegate: Knob {
                      value: root.live ? (root.live[modelData.key] || 0) : 0
                      maximum: modelData.max
                      label: modelData.key === "type" && root.st.config.amp_type_labels && root.live && root.st.config.amp_type_labels[String(root.live.type)]
                             ? root.st.config.amp_type_labels[String(root.live.type)] : modelData.label
                      selected: root.params.indexOf(modelData) === root.paramCursor
                      enabled: !sec.sw || (root.live && root.live[sec.sw.key] > 0)
                      foreground: root.foreground; accent: root.accent; dim: root.dim; fontFamily: root.fontFamily
                      onChangeRequested: function(v) { root.paramCursor = root.params.indexOf(modelData); root.setParam(modelData.key, v) }
                    }
                  }
                }
              }
            }
            Txt {
              visible: !!root.variant && root.params.length > 0
              color: root.dim
              Layout.fillWidth: true
              wrapMode: Text.WordWrap
              text: root.params.length ? "Selected: " + root.params[root.paramCursor].label + " — " + (root.params[root.paramCursor].note || "") + " [evidence: " + root.params[root.paramCursor].evidence + "]  ·  j/k select · h/l adjust · Enter toggles switches" : ""
            }
            Section {
              visible: !!root.variant
              Txt { text: "Impulse responses"; font.bold: true }
              Txt {
                Layout.fillWidth: true; wrapMode: Text.WordWrap; color: root.dim
                text: "Import with a dry run first; writing an IR always backs up all 8 slots:\nguitar-studio pedal ir import cab.wav --slot 3   (then add --yes)\nguitar-studio pedal ir export --dest ~/IRs"
              }
            }
          }
        }

        // ============================================================ TONE LIBRARY
        ColumnLayout {
          spacing: Style.space(8)
          RowLayout {
            Layout.fillWidth: true
            TextField {
              id: genField
              Layout.fillWidth: true
              placeholderText: "AI Tone Studio (g): e.g. Pink Floyd - Comfortably Numb solo"
              onAccepted: { if (text.trim()) root.run(["tone", "generate", text.trim()], ""); keys.forceActiveFocus() }
              Keys.onEscapePressed: keys.forceActiveFocus()
            }
          }
          Section {
            visible: !!root.generated
            RowLayout {
              Txt { text: root.generated ? root.generated.request : ""; font.bold: true; Layout.fillWidth: true; elide: Text.ElideRight }
              Chip { label: "Apply (A)"; onClicked: root.run(["tone", "generate", root.generated.request, "--apply"], "Applied (volatile) — u to undo") }
              Chip { label: "Save (s)"; onClicked: root.run(["tone", "generate", root.generated.request, "--save", root.generated.request], "Saved to library") }
              Chip { label: "×"; onClicked: root.generated = null }
            }
            Txt {
              Layout.fillWidth: true; wrapMode: Text.WordWrap; color: root.dim
              text: root.generated ? ("Pedal: " + Object.keys(root.generated.pedal).map(function(k) { return k + "=" + root.generated.pedal[k] }).join("  ")
                    + (Object.keys(root.generated.linux_fx).length ? "\nLinux FX: " + Object.keys(root.generated.linux_fx).join(", ") : "")
                    + (root.generated.notes.length ? "\n• " + root.generated.notes.join("\n• ") : "")
                    + "\n(" + root.generated.confidence + ") " + root.generated.disclaimer) : ""
            }
          }
          TextField {
            id: searchField
            Layout.fillWidth: true
            placeholderText: "Search (/) by name, artist, song, genre or tag"
            onTextChanged: { root.toneQuery = text; root.toneCursor = 0 }
            onAccepted: keys.forceActiveFocus()
            Keys.onEscapePressed: keys.forceActiveFocus()
          }
          ListView {
            id: toneList
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: root.tones
            currentIndex: root.toneCursor
            spacing: Style.space(2)
            delegate: Rectangle {
              width: toneList.width
              implicitHeight: Style.space(40)
              radius: Style.space(7)
              color: index === root.toneCursor ? root.alpha(root.accent, 0.22) : "transparent"
              RowLayout {
                anchors.fill: parent; anchors.leftMargin: Style.space(8); anchors.rightMargin: Style.space(8)
                Txt { text: modelData.favorite ? "★" : "☆"; color: modelData.favorite ? root.accent : root.dim }
                ColumnLayout {
                  spacing: 0
                  Layout.fillWidth: true
                  Txt { text: modelData.name; font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true }
                  Txt { text: [modelData.artist, modelData.song, modelData.genre].filter(function(x) { return x }).join(" · ") + (modelData.tags.length ? "  #" + modelData.tags.join(" #") : "")
                        color: root.dim; font.pixelSize: Style.space(11); elide: Text.ElideRight; Layout.fillWidth: true }
                }
                Txt { text: modelData.variant; color: root.dim; font.pixelSize: Style.space(11) }
              }
              MouseArea { anchors.fill: parent; onClicked: root.toneCursor = index; onDoubleClicked: root.run(["tone", "apply", modelData.id], "Applied (volatile) — u to undo") }
            }
          }
          Txt {
            Layout.fillWidth: true; wrapMode: Text.WordWrap; color: root.dim
            text: root.tones.length ? "j/k select · Enter apply (volatile) · u undo · f favourite · / search · g generate"
                                    : "No tones yet. Generate one above, or: guitar-studio tone save \"My clean\" --tags clean"
          }
        }

        // ============================================================ DEV TOOLS (read-only)
        Flickable {
          contentHeight: devCol.implicitHeight
          clip: true
          ColumnLayout {
            id: devCol
            width: parent.width
            spacing: Style.space(10)
            Txt { text: "Read-only engineering view. No arbitrary memory writes are exposed here."; color: root.dim }
            Section {
              Txt { text: "USB"; font.bold: true }
              Repeater {
                model: root.dev ? root.dev.usb : []
                delegate: Txt {
                  Layout.fillWidth: true; wrapMode: Text.WordWrap
                  text: modelData.id + "  " + (modelData.product || "") + "  bcd " + modelData.bcdDevice + "  " + modelData.speed_mbps + " Mb/s\n  "
                        + modelData.interfaces.map(function(i) { return "#" + i.number + " " + i.class + (i.driver ? " (" + i.driver + ")" : "") + " eps " + i.endpoints.map(function(e) { return e.address + "/" + e.type }).join(",") }).join("\n  ")
                        + (modelData.rawmidi.length ? "\n  rawmidi " + modelData.rawmidi.join(" ") : "")
                }
              }
              Txt { visible: !root.dev || !root.dev.usb.length; text: "No known device on USB."; color: root.dim }
            }
            Section {
              Txt { text: "PipeWire"; font.bold: true }
              Txt {
                Layout.fillWidth: true; wrapMode: Text.WordWrap; color: root.dim
                text: root.dev && root.dev.pipewire_settings ? "clock: " + JSON.stringify(root.dev.pipewire_settings) : ""
              }
              Repeater {
                model: root.dev ? (root.dev.our_nodes || []) : []
                delegate: Txt { text: "● " + modelData.name + " (" + modelData.class + ", " + modelData.state + ")" }
              }
              Txt { text: root.dev ? "inputs " + root.dev.inputs.length + " · outputs " + root.dev.outputs.length : ""; color: root.dim }
            }
            Section {
              Txt { text: "Parameter map" + (root.variant ? " — " + root.variant.name + " (chip " + root.variant.chip_id + ")" : ""); font.bold: true }
              Repeater {
                model: root.params
                delegate: Txt {
                  Layout.fillWidth: true; elide: Text.ElideRight; font.pixelSize: Style.space(11)
                  text: "0x" + ("0" + modelData.offset.toString(16)).slice(-2) + "  " + modelData.key + "  0…" + modelData.max + "  [" + modelData.evidence + "]  " + modelData.note
                }
              }
            }
            Section {
              RowLayout { Txt { text: "SysEx command history"; font.bold: true; Layout.fillWidth: true } Chip { label: "Reload (r)"; onClicked: root.loadDev() } }
              Repeater {
                model: root.history.slice(0, 40)
                delegate: Txt {
                  Layout.fillWidth: true; elide: Text.ElideRight; font.pixelSize: Style.space(11)
                  color: modelData.dir === "tx" ? root.foreground : root.dim
                  text: (modelData.dir === "tx" ? "→ " : "← ") + modelData.cmd + (modelData.bank !== undefined ? " bank " + modelData.bank + " " + modelData.addr + " len " + modelData.length : "")
                        + (modelData.payload ? "  " + modelData.payload : "") + (modelData.text ? "  " + modelData.text : "") + (modelData.data ? "  " + modelData.data : "")
                }
              }
              Txt { visible: !root.history.length; text: "No commands yet."; color: root.dim }
            }
          }
        }

        // ============================================================ JBL: transport, profiles, latency lab
        Flickable {
          contentHeight: jblCol.implicitHeight
          clip: true
          ColumnLayout {
            id: jblCol
            width: parent.width
            spacing: Style.space(10)

            Section {
              RowLayout {
                Txt { text: "JBL connection"; font.bold: true; Layout.fillWidth: true }
                Repeater {
                  model: [["usb", "USB-C"], ["bluetooth", "Bluetooth"], ["auto", "Auto"]]
                  delegate: Chip { label: modelData[1]; on: !!root.tr && root.tr.preference === modelData[0]; onClicked: root.setTransport(modelData[0]) }
                }
              }
              RowLayout {
                Dot { ok: !!(root.tr && root.tr.available.usb) }
                Txt { text: "USB-C"; Layout.preferredWidth: Style.space(90) }
                Txt { Layout.fillWidth: true; color: root.dim; elide: Text.ElideRight
                      text: root.tr && root.tr.available.usb ? root.tr.available.usb.description + " · " + (root.tr.available.usb.rate || 48000) + " Hz PCM" : "not present (speaker in USB mode + cable)" }
              }
              RowLayout {
                Dot { ok: !!(root.tr && root.tr.available.bluetooth) }
                Txt { text: "Bluetooth"; Layout.preferredWidth: Style.space(90) }
                Txt { Layout.fillWidth: true; color: root.dim; elide: Text.ElideRight
                      text: root.tr && root.tr.available.bluetooth ? "A2DP · codec " + (root.tr.available.bluetooth.codec || "?").toUpperCase()
                            : (root.st && root.st.jbl.bluetooth.paired ? "paired, not connected" : "not paired") }
              }
              Row2 {
                k: "In use"
                v: !root.tr ? "…" : root.tr.active && root.tr.active.linked_to.length
                   ? "confirmed: " + root.tr.active.linked_to.map(function(n) { return n.transport + (n.codec ? " " + n.codec.toUpperCase() : "") }).join(", ")
                     + (root.tr.active.duplicates ? " · DUPLICATE ROUTE" : "")
                   : (root.tr.selected.transport ? root.tr.selected.transport + " (monitoring off)" : "nothing available for '" + root.tr.preference + "'")
              }
              Txt {
                Layout.fillWidth: true; wrapMode: Text.WordWrap; color: root.dim; font.pixelSize: Style.space(11)
                text: "Auto = USB-C first, Bluetooth as fallback. Switching ramps the stream down, moves it, and ramps it up; the system output is never changed."
              }
            }

            Section {
              RowLayout {
                Txt { text: "Performance"; font.bold: true; Layout.fillWidth: true }
                Repeater {
                  model: root.profileKeys
                  delegate: Chip { label: root.profileNames[modelData]; on: !!root.st && root.st.profile === modelData; onClicked: root.setProfile(modelData) }
                }
              }
              Row2 {
                k: "Quantum"
                v: !root.st ? "" : root.st.config.latency + " @ 48 kHz = " + (root.st.config.latency / 48).toFixed(2) + " ms nominal"
                   + (root.monitoring && root.st.monitor.measured_latency && root.st.monitor.measured_latency.quantum
                      ? " · graph runs " + root.st.monitor.measured_latency.quantum : "")
              }
              Row2 {
                k: "BT best"
                v: root.st && root.st.bt_optimized
                   ? root.st.bt_optimized.codec.toUpperCase() + " @ " + root.st.bt_optimized.quantum + " · median " + root.st.bt_optimized.median_ms + " ms (measured " + root.st.bt_optimized.when.slice(0, 10) + ")"
                   : "not measured yet (Optimize)"
              }
            }

            Section {
              Txt { text: "Latency Lab"; font.bold: true }
              RowLayout {
                Chip { label: root.armed === "measure" ? "Confirm" : "Measure (m)"; danger: root.armed === "measure"; onClicked: root.measure() }
                Chip { label: root.armed === "bench" ? "Confirm" : "USB vs BT (b)"; danger: root.armed === "bench"; onClicked: root.benchmark() }
                Chip { label: root.armed === "optimize" ? "Confirm" : "Optimize BT (o)"; danger: root.armed === "optimize"; onClicked: root.optimize() }
              }
              Row2 { k: "Microphone"; v: root.st && root.st.lab_mic ? root.st.lab_mic : "Fifine not connected" }
              Repeater {
                model: root.st && root.st.latency_results ? root.st.latency_results : []
                delegate: Txt {
                  Layout.fillWidth: true; elide: Text.ElideRight; font.pixelSize: Style.space(11)
                  text: modelData.when.slice(5, 16).replace("T", " ") + "  " + modelData.transport + (modelData.codec ? " " + modelData.codec.toUpperCase() : "")
                        + " q" + modelData.quantum + "  " + root.latText(modelData.latency_ms) + "  " + modelData.detected + "/" + modelData.bursts
                }
              }
              Txt {
                visible: !(root.st && root.st.latency_results && root.st.latency_results.length)
                Layout.fillWidth: true; wrapMode: Text.WordWrap; color: root.dim
                text: "No acoustic measurement yet. Nominal latency (above) is PipeWire's buffer only; the lab measures speaker → air → microphone."
              }
            }

            Section {
              RowLayout { Txt { text: "Codecs & LE Audio"; font.bold: true; Layout.fillWidth: true } Chip { label: "Reload (r)"; onClicked: root.loadCodecs() } }
              Row2 {
                k: "Offered by JBL"
                v: !root.codecInfo ? "…" : root.codecInfo.connected
                   ? root.codecInfo.offered_by_speaker.map(function(o) { return o.codec.toUpperCase() + (o.codec === root.codecInfo.active ? " (active)" : "") }).join(", ") || "none listed"
                   : "connect via Bluetooth to read"
              }
              Row2 { k: "Adapter"; v: root.codecInfo && root.codecInfo.le_audio ? (root.codecInfo.le_audio.host.chipset || "?") + " · CIS " + (root.codecInfo.le_audio.host.controller_cis_central ? "yes" : "no") + " · BlueZ " + root.codecInfo.le_audio.host.bluez_version : "…" }
              Row2 { k: "LC3 (LE Audio)"; v: root.codecInfo && root.codecInfo.le_audio ? (root.codecInfo.le_audio.lc3_unicast_possible ? "possible" : "not available") : "…" }
              Repeater {
                model: root.codecInfo && root.codecInfo.le_audio ? root.codecInfo.le_audio.blockers : []
                delegate: Txt { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: root.dim; font.pixelSize: Style.space(11); text: "• " + modelData }
              }
            }
            Txt {
              Layout.fillWidth: true; wrapMode: Text.WordWrap; color: root.dim
              text: "c cycle USB-C/Bluetooth/Auto · ←/→ profile · m measure · b USB vs BT · o optimize (each asks twice) · space monitor · p PANIC"
            }
          }
        }
      }
    }
  }
}
