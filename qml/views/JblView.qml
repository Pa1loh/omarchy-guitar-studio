import QtQuick
import QtQuick.Layouts
import "../components"
import "../lib/logic.js" as L

// JBL Boombox 4: transport, battery, latency profile, Latency Lab and codec / LE Audio diagnostics.
ColumnLayout {
  id: v
  required property var app
  required property ThemeTokens t
  spacing: t.s4

  readonly property var jbl: app.st ? app.st.jbl : null
  readonly property var results: app.st && app.st.latency_results ? app.st.latency_results : []
  readonly property var last: results.length ? results[0] : null
  readonly property var profiles: [
    { key: "ultra", label: "Ultra", hint: "64 · 1.3 ms", tip: "64 frames: lowest buffer, highest CPU wake-up rate; xruns were seen on this laptop" },
    { key: "performance", label: "Performance", hint: "128 · 2.7 ms", tip: "128 frames: live playing" },
    { key: "balanced", label: "Balanced", hint: "256 · 5.3 ms", tip: "256 frames: default" },
    { key: "hq", label: "High Quality", hint: "512 · 10.7 ms", tip: "512 frames: backing tracks / listening" }
  ]

  // ---- connection
  Card {
    t: v.t
    Layout.fillWidth: true
    title: "Connection"
    icon: v.t.icon("jbl")
    subtitle: "moves only Guitar Studio's stream — the system output is never changed"
    actions: [ StudioButton { t: v.t; compact: true; variant: "ghost"; text: "Restore defaults"; armed: v.app.armed === "restore"; onClicked: v.app.restoreDefaults() } ]
    TransportSwitch {
      t: v.t
      Layout.fillWidth: true
      preference: v.app.tr ? v.app.tr.preference : "auto"
      pending: v.app.pendingTransport
      usbAvailable: !!(v.app.tr && v.app.tr.available.usb)
      btAvailable: !!(v.app.tr && v.app.tr.available.bluetooth)
      usbDetail: v.app.tr && v.app.tr.available.usb ? "PCM " + (v.app.tr.available.usb.rate || 48000) + " Hz" : "speaker in USB mode + cable"
      btDetail: v.app.tr && v.app.tr.available.bluetooth ? (v.app.tr.available.bluetooth.codec || "?").toUpperCase()
                : v.jbl && v.jbl.bluetooth && v.jbl.bluetooth.paired ? "paired, not connected" : "not paired"
      confirmed: v.app.confirmedTransport
      duplicate: !!(v.app.tr && v.app.tr.active && v.app.tr.active.duplicates)
      onRequested: function(m) { v.app.setTransport(m) }
    }
    RowLayout {
      Layout.fillWidth: true
      spacing: v.t.s3
      StatTile { t: v.t; caption: "Battery"; value: v.jbl && v.jbl.bluetooth && v.jbl.bluetooth.battery !== null && v.jbl.bluetooth.battery !== undefined ? String(v.jbl.bluetooth.battery) : "—"
                 unit: "%"; kind: v.jbl && v.jbl.bluetooth && v.jbl.bluetooth.battery !== null && v.jbl.bluetooth.battery !== undefined ? "BlueZ battery service" : "not exposed by the speaker" }
      StatTile { t: v.t; caption: "USB firmware"; value: v.jbl && v.jbl.usb && v.jbl.usb.present ? String(v.jbl.usb.usb_revision || "?") : "—"; kind: "USB descriptor" }
      StatTile { t: v.t; caption: "Safe mode"; value: v.jbl && v.jbl.safe_mode ? "ON" : "—"; tone: v.t.ok; kind: "cap " + v.app.volumeCap + "% · ramps · no autoplay" }
      Item { Layout.fillWidth: true }
      Text {
        Layout.preferredWidth: v.t.px(260)
        wrapMode: Text.Wrap
        text: "EQ and power controls are not offered: no documented command exists and unknown commands are never sent to the speaker."
        color: v.t.textFaint; font.family: v.t.sansFamily; font.pixelSize: v.t.fontXs
      }
    }
  }

  // ---- performance profile
  Card {
    t: v.t
    Layout.fillWidth: true
    title: "Latency profile"
    icon: v.t.icon("latency")
    subtitle: "per-stream buffer at 48 kHz — PipeWire's global settings are not modified"
    Segmented {
      t: v.t
      Layout.fillWidth: true
      large: true
      model: v.profiles
      current: v.app.st ? v.app.st.profile : "balanced"
      pendingKey: v.app.pendingProfile
      onSelected: function(k) { v.app.setProfile(k) }
    }
    RowLayout {
      Layout.fillWidth: true
      spacing: v.t.s3
      StatTile { t: v.t; caption: "Requested"; value: L.msText(v.app.cfg.latency || 256); unit: "ms"; kind: "nominal: " + (v.app.cfg.latency || 256) + " frames" }
      StatTile { t: v.t; caption: "Graph"; value: v.app.monitoring && v.app.st.monitor.measured_latency ? String(v.app.st.monitor.measured_latency.ms) : "—"; unit: "ms"
                 kind: v.app.demo ? "demo value" : v.app.monitoring ? "quantum in use (pw-top)" : "start monitoring to read" }
      StatTile { t: v.t; caption: "Bluetooth best"; value: v.app.st && v.app.st.bt_optimized ? String(v.app.st.bt_optimized.median_ms) : "—"; unit: "ms"
                 kind: v.app.st && v.app.st.bt_optimized ? (v.app.demo ? "demo · " : "measured · ") + v.app.st.bt_optimized.codec.toUpperCase() + " @ " + v.app.st.bt_optimized.quantum : "run Optimize" }
      Item { Layout.fillWidth: true }
    }
  }

  // ---- latency lab
  Card {
    t: v.t
    Layout.fillWidth: true
    title: "Latency Lab"
    icon: v.t.icon("lab")
    subtitle: "acoustic: speaker → air → microphone · opt-in, quiet, stops on PANIC or audio loss"
    highlight: v.app.isBusy("lab")
    RowLayout {
      Layout.fillWidth: true
      spacing: v.t.s2
      StatusIndicator { t: v.t; level: v.app.st && v.app.st.lab_mic ? "ok" : "off"; label: "Microphone"; detail: v.app.st && v.app.st.lab_mic ? v.app.st.lab_mic : "connect the Fifine" }
      Item { Layout.fillWidth: true }
      StudioButton { t: v.t; variant: "primary"; icon: v.t.icon("lab"); text: "Measure"; armed: v.app.armed === "measure"; busy: v.app.isBusy("lab")
                     enabled: !!(v.app.st && v.app.st.lab_mic) || v.app.demo; tip: "Short quiet bursts on the selected transport (asks twice)"; onClicked: v.app.measure("") }
      StudioButton { t: v.t; text: "USB-C vs Bluetooth"; armed: v.app.armed === "bench"; enabled: !v.app.isBusy("lab") && (!!(v.app.st && v.app.st.lab_mic) || v.app.demo); onClicked: v.app.benchmark() }
      StudioButton { t: v.t; text: "Optimize Bluetooth"; icon: v.t.icon("auto"); armed: v.app.armed === "optimize"; enabled: !v.app.isBusy("lab") && (!!(v.app.st && v.app.st.lab_mic) || v.app.demo)
                     tip: "Measure every codec the speaker offers × each profile; keep the fastest stable one"; onClicked: v.app.optimize() }
    }
    RowLayout {
      visible: !!v.last
      Layout.fillWidth: true
      spacing: v.t.s3
      StatTile { t: v.t; caption: "Median"; value: v.last && v.last.latency_ms ? String(v.last.latency_ms.median) : "—"; unit: "ms"; kind: v.app.demo ? "demo value" : "measured"
                 tone: v.last && v.last.latency_ms ? (v.last.latency_ms.median < 20 ? v.t.ok : v.last.latency_ms.median < 35 ? v.t.warn : v.t.danger) : v.t.text }
      StatTile { t: v.t; caption: "P95"; value: v.last && v.last.latency_ms ? String(v.last.latency_ms.p95) : "—"; unit: "ms"; kind: v.app.demo ? "demo value" : "measured" }
      StatTile { t: v.t; caption: "Jitter"; value: v.last && v.last.latency_ms ? String(v.last.latency_ms.jitter_std) : "—"; unit: "ms"; kind: "std dev" }
      StatTile { t: v.t; caption: "Detected"; value: v.last ? v.last.detected + "/" + v.last.bursts : "—"; kind: v.last ? L.transportName(v.last.transport) + (v.last.codec ? " " + v.last.codec.toUpperCase() : "") + " · q" + v.last.quantum : "" }
      Item { Layout.fillWidth: true }
      Badge { t: v.t; visible: v.app.demo; text: "demo numbers — not measurements"; tone: v.t.warn }
    }
    Repeater {
      model: v.results
      RowLayout {
        Layout.fillWidth: true
        spacing: v.t.s3
        Text { text: String(modelData.when).slice(5, 16).replace("T", " "); color: v.t.textFaint; font.family: v.t.monoFamily; font.pixelSize: v.t.fontXs; Layout.preferredWidth: v.t.px(90) }
        Badge { t: v.t; text: L.transportName(modelData.transport) + (modelData.codec ? " " + modelData.codec : ""); tone: modelData.transport === "usb" ? v.t.ok : v.t.info }
        Rectangle {                                   // latency bar (0-250 ms)
          Layout.fillWidth: true
          implicitHeight: v.t.px(8)
          radius: 4
          color: v.t.alpha(v.t.text, 0.07)
          Rectangle {
            width: parent.width * Math.min(1, (modelData.latency_ms ? modelData.latency_ms.median : 0) / 250)
            height: parent.height; radius: 4
            color: !modelData.latency_ms ? v.t.off : modelData.latency_ms.median < 20 ? v.t.ok : modelData.latency_ms.median < 35 ? v.t.warn : v.t.danger
          }
        }
        Text { text: modelData.latency_ms ? modelData.latency_ms.median + " ms" : "no detection"; color: v.t.text; font.family: v.t.monoFamily; font.pixelSize: v.t.fontSm; Layout.preferredWidth: v.t.px(80); horizontalAlignment: Text.AlignRight }
        Text { text: "q" + modelData.quantum + " · " + modelData.detected + "/" + modelData.bursts + (modelData.aborted ? " · stopped" : ""); color: modelData.aborted ? v.t.danger : v.t.textDim
               font.family: v.t.monoFamily; font.pixelSize: v.t.fontXs; Layout.preferredWidth: v.t.px(120) }
      }
    }
    Text {
      visible: !v.results.length
      Layout.fillWidth: true
      wrapMode: Text.Wrap
      text: "No acoustic measurement yet. The buffer figures above are nominal; only the Lab measures the real speaker. Place the Fifine ~50 cm from the JBL."
      color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm
    }
    Text {
      Layout.fillWidth: true
      wrapMode: Text.Wrap
      text: "< 20 ms comfortable for live guitar (experimental target, not guaranteed) · 20–35 ms marginal · > 35 ms use USB-C to play and Bluetooth for backing tracks."
      color: v.t.textFaint; font.family: v.t.sansFamily; font.pixelSize: v.t.fontXs
    }
  }

  // ---- codecs & LE Audio
  Card {
    t: v.t
    Layout.fillWidth: true
    title: "Codecs & LE Audio"
    icon: v.t.icon("bluetooth")
    subtitle: "negotiated with the speaker · LC3 needs LE Audio on both sides"
    actions: [ StudioButton { t: v.t; compact: true; icon: v.t.icon("refresh"); text: "Reload"; busy: v.app.isBusy("codecs"); onClicked: v.app.loadCodecs() } ]
    readonly property var ci: v.app.codecInfo
    RowLayout {
      Layout.fillWidth: true
      spacing: v.t.s2
      Text { text: "Offered by the JBL"; color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm; Layout.preferredWidth: v.t.px(150) }
      Repeater {
        model: v.app.codecInfo && v.app.codecInfo.connected ? v.app.codecInfo.offered_by_speaker : []
        Badge { t: v.t; text: modelData.codec + (modelData.codec === v.app.codecInfo.active ? " · active" : ""); tone: modelData.codec === v.app.codecInfo.active ? v.t.ok : v.t.accent; solid: modelData.codec === v.app.codecInfo.active }
      }
      Text { visible: !(v.app.codecInfo && v.app.codecInfo.connected); text: v.app.codecInfo ? "connect over Bluetooth to read" : "…"; color: v.t.textFaint; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm }
      Item { Layout.fillWidth: true }
    }
    RowLayout {
      Layout.fillWidth: true
      spacing: v.t.s3
      StatusIndicator { t: v.t; level: v.app.codecInfo && v.app.codecInfo.le_audio && v.app.codecInfo.le_audio.host.controller_cis_central ? "ok" : "off"
                        label: "Adapter"; detail: v.app.codecInfo && v.app.codecInfo.le_audio ? (v.app.codecInfo.le_audio.host.chipset || "?") + " · CIS " + (v.app.codecInfo.le_audio.host.controller_cis_central ? "yes" : "no") : "…" }
      StatusIndicator { t: v.t; level: v.app.codecInfo && v.app.codecInfo.le_audio && v.app.codecInfo.le_audio.host.bluez_bap_enabled ? "ok" : "warn"
                        label: "BlueZ"; detail: v.app.codecInfo && v.app.codecInfo.le_audio ? v.app.codecInfo.le_audio.host.bluez_version + (v.app.codecInfo.le_audio.host.bluez_bap_enabled ? " · BAP" : " · no BAP") : "…" }
      StatusIndicator { t: v.t; level: v.app.codecInfo && v.app.codecInfo.le_audio && v.app.codecInfo.le_audio.lc3_unicast_possible ? "ok" : "error"
                        label: "LC3"; detail: v.app.codecInfo && v.app.codecInfo.le_audio ? (v.app.codecInfo.le_audio.lc3_unicast_possible ? "possible" : "not available today") : "…" }
      Item { Layout.fillWidth: true }
    }
    Repeater {
      model: v.app.codecInfo && v.app.codecInfo.le_audio ? v.app.codecInfo.le_audio.blockers : []
      Text { Layout.fillWidth: true; wrapMode: Text.Wrap; text: "• " + modelData; color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm }
    }
  }
}
