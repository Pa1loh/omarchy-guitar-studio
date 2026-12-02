import QtQuick
import QtQuick.Layouts
import "../components"
import "../lib/logic.js" as L

// Studio: devices + monitoring, presets A/B/C, the Cube Baby signal chain, Linux FX and IRs.
ColumnLayout {
  id: v
  required property var app
  required property ThemeTokens t
  spacing: t.s4

  readonly property var vals: app.values(app.slot)
  readonly property var blocks: L.groupParams(app.params, vals, app.typeLabels)
  readonly property var pendingForSlot: app.overlay[app.slot] || ({})
  property string focusKey: ""
  readonly property var focusParam: {
    for (let i = 0; i < app.params.length; i++) if (app.params[i].key === focusKey) return app.params[i]
    return null
  }

  // ================================================================ signal flow
  RowLayout {
    Layout.fillWidth: true
    spacing: v.t.s3
    DeviceCard {
      t: v.t
      Layout.fillWidth: true
      Layout.preferredWidth: 3
      Layout.fillHeight: true
      role: "INPUT · PEDAL"
      icon: v.t.icon("guitar")
      name: v.app.variant ? v.app.variant.name : "Cube Baby"
      status: v.app.pedalError ? "error" : v.app.pedalOn ? "ok" : "off"
      statusText: v.app.pedalError ? v.app.st.pedal.error : v.app.pedalOn ? (v.app.st.pedal.mock ? "simulated pedal" : "connected over USB") : "not connected — plug the Cube Baby by USB"
      details: v.app.pedalOn ? ["chip " + (v.app.st.pedal.chip_id || "?") + " · USB loopback " + (v.app.st.pedal.loopback ? "on" : "off"),
                                "Live values are estimated: the pedal does not report its RAM"] : []
      badges: v.app.pedalOn ? [{ text: "estimated live state", tone: v.t.info }].concat(v.app.st.pedal.mock ? [{ text: "simulated", tone: v.t.warn }] : []) : []
    }
    Text { text: v.t.icon("arrow"); color: v.t.textFaint; font.family: v.t.monoFamily; font.pixelSize: v.t.fontXl }
    DeviceCard {
      t: v.t
      Layout.fillWidth: true
      Layout.preferredWidth: 3
      Layout.fillHeight: true
      role: "OUTPUT · SPEAKER"
      icon: v.app.confirmedTransport === "bluetooth" ? v.t.icon("bluetooth") : v.t.icon("speaker")
      name: v.app.tr && v.app.tr.selected.sink ? v.app.tr.selected.sink.description : "No JBL available"
      status: v.app.tr && v.app.tr.active && v.app.tr.active.duplicates ? "error" : v.app.confirmedTransport ? "live" : v.app.tr && v.app.tr.selected.sink ? "ok" : "off"
      statusText: v.app.tr && v.app.tr.active && v.app.tr.active.duplicates ? "duplicate route — press PANIC"
                  : v.app.confirmedTransport ? "in use · " + L.transportName(v.app.confirmedTransport) + (v.app.demo ? " (demo)" : " (confirmed by PipeWire)")
                  : v.app.tr && v.app.tr.selected.transport ? L.transportName(v.app.tr.selected.transport) + " ready · monitoring off" : "speaker off or not connected"
      details: v.app.tr && v.app.tr.selected.sink ? [(v.app.tr.selected.sink.codec ? "codec " + v.app.tr.selected.sink.codec.toUpperCase() + " · " : "PCM · ")
                                                     + (v.app.tr.selected.sink.rate || 48000) + " Hz · preference " + L.transportName(v.app.tr.preference)] : []
      badges: v.app.st && v.app.st.jbl && v.app.st.jbl.safe_mode ? [{ text: "safe mode · cap " + v.app.volumeCap + "%", tone: v.t.ok }] : []
    }
    Card {
      t: v.t
      Layout.fillWidth: true
      Layout.preferredWidth: 4
      Layout.fillHeight: true
      title: "Monitoring"
      icon: v.t.icon("headphones")
      highlight: v.app.monitoring
      RowLayout {
        spacing: v.t.s4
        EffectKnob {
          t: v.t
          diameter: v.t.px(72)
          label: "Volume"; unit: "%"
          to: v.app.volumeCap
          value: v.app.volume
          pending: v.app.pendingVolume !== null
          onChangeRequested: function(x) { v.app.setVolume(x) }
        }
        LevelMeter {
          t: v.t
          vertical: true
          implicitHeight: v.t.px(92)
          active: !!v.app.level
          db: v.app.level ? v.app.level.peak_db : -90
          clipping: !!(v.app.level && v.app.level.clip_hold)
        }
        ColumnLayout {
          spacing: v.t.s2
          Layout.fillWidth: true
          StatTile {
            t: v.t
            Layout.fillWidth: true
            caption: "Buffer"
            value: v.app.monitoring && v.app.st.monitor.measured_latency ? String(v.app.st.monitor.measured_latency.ms) : L.msText(v.app.cfg.latency || 256)
            unit: "ms"
            kind: v.app.monitoring && v.app.st.monitor.measured_latency ? (v.app.demo ? "demo value" : "graph quantum (measured)") : "requested (nominal)"
          }
          Text {
            Layout.fillWidth: true
            text: v.app.level ? v.app.level.peak_db + " dBFS peak" + (v.app.demo ? " (demo)" : "") : "no signal"
            color: v.app.level && v.app.level.clip_hold ? v.t.danger : v.t.textDim
            font.family: v.t.monoFamily; font.pixelSize: v.t.fontXs
          }
        }
      }
    }
  }

  // ================================================================ presets
  Card {
    t: v.t
    Layout.fillWidth: true
    title: "Presets"
    icon: v.t.icon("pick")
    subtitle: "slot buttons choose what you edit — the pedal's footswitch chooses what plays"
    actions: [
      StudioButton { t: v.t; compact: true; icon: v.t.icon("undo"); text: "Undo tone"; onClicked: v.app.undoTone(); tip: "Restore the values before the last applied tone" },
      StudioButton { t: v.t; compact: true; icon: v.t.icon("download"); text: "Backup"; busy: v.app.isBusy("backup"); onClicked: v.app.backupPedal(); tip: "Read presets and all IRs into a local backup (read-only)" },
      StudioButton { t: v.t; compact: true; icon: v.t.icon("save"); text: "Save to pedal"; armed: v.app.armed === "save"; busy: v.app.isBusy("save")
                     enabled: v.app.pedalOn && v.app.isEdited(v.app.slot); onClicked: v.app.savePedal()
                     tip: "Write the values shown here into the pedal's memory (backup first, verified). Asks twice." }
    ]
    RowLayout {
      Layout.fillWidth: true
      spacing: v.t.s3
      Repeater {
        model: ["A", "B", "C"]
        PresetCard {
          t: v.t
          Layout.fillWidth: true
          slot: modelData
          name: v.app.slotName(modelData)
          detail: L.presetDetail(v.app.values(modelData), v.app.typeLabels)
          editTarget: v.app.slot === modelData
          edited: v.app.isEdited(modelData)
          enabled: !!v.app.variant
          onClicked: v.app.selectSlot(modelData)
        }
      }
    }
    RowLayout {
      Layout.fillWidth: true
      visible: !!v.app.variant
      spacing: v.t.s2
      StudioField {
        id: rename
        t: v.t
        Layout.preferredWidth: v.t.px(260)
        icon: v.t.icon("pick")
        placeholderText: "Name slot " + v.app.slot + " (e.g. Clean, Lead)…"
        onAccepted: { v.app.renameSlot(v.app.slot, text); text = "" }
      }
      Text {
        Layout.fillWidth: true
        text: "Names are kept by Guitar Studio (the pedal stores none). Unsaved edits are lost when the pedal is unplugged."
        color: v.t.textFaint; font.family: v.t.sansFamily; font.pixelSize: v.t.fontXs; wrapMode: Text.Wrap
      }
    }
  }

  // ================================================================ Cube Baby chain
  Card {
    t: v.t
    Layout.fillWidth: true
    title: "Signal chain — Cube Baby"
    icon: v.t.icon("chain")
    subtitle: v.app.variant ? "slot " + v.app.slot + (v.app.slotName(v.app.slot) ? " · " + v.app.slotName(v.app.slot) : "") + " · edits are live and volatile until saved" : ""
    Text {
      visible: !v.app.variant
      Layout.fillWidth: true
      text: v.app.pedalError ? "The pedal did not answer: " + v.app.st.pedal.error + ". Unplug/replug it and press Ctrl+R."
            : v.app.pedalOn ? "Unknown pedal variant: editing is disabled (read-only). See Dev Tools."
            : "Connect the Cube Baby by USB to edit its effect chain."
      color: v.app.pedalError ? v.t.danger : v.t.textDim
      font.family: v.t.sansFamily; font.pixelSize: v.t.fontMd; wrapMode: Text.Wrap
    }
    Flow {
      Layout.fillWidth: true
      spacing: v.t.s3
      Repeater {
        model: v.blocks
        EffectBlock {
          t: v.t
          title: modelData.title
          subtitle: modelData.subtitle
          sectionKey: modelData.key
          on: modelData.on
          toggleable: modelData.toggleable
          pendingToggle: v.pendingForSlot[modelData.key] !== undefined
          knobs: modelData.knobs
          pendingKeys: v.pendingForSlot
          selectedKey: v.focusKey
          onToggled: v.app.toggleSection(modelData.key)
          onKnobChanged: function(key, value) { v.focusKey = key; v.app.setParam(key, value) }
          onKnobFocused: function(key) { v.focusKey = key }
        }
      }
    }
    RowLayout {
      visible: !!v.focusParam
      Layout.fillWidth: true
      spacing: v.t.s2
      Badge { t: v.t; text: v.focusParam ? v.focusParam.evidence : ""; tone: v.focusParam && v.focusParam.evidence === "hardware" ? v.t.ok : v.t.info }
      Text {
        Layout.fillWidth: true
        text: v.focusParam ? v.focusParam.label + " · 0–" + v.focusParam.max + (v.focusParam.note ? " · " + v.focusParam.note : "") : ""
        color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm; elide: Text.ElideRight
      }
    }
  }

  // ================================================================ Linux FX
  Card {
    t: v.t
    Layout.fillWidth: true
    title: "Linux FX — PipeWire"
    icon: v.t.icon("wave")
    subtitle: "runs after the pedal, inside PipeWire (C); changes apply when monitoring (re)starts"
    Flow {
      Layout.fillWidth: true
      spacing: v.t.s3
      Repeater {
        model: L.fxBlocks(v.app.st ? v.app.st.fx : null, v.app.fxOverlay)
        EffectBlock {
          t: v.t
          title: modelData.title
          subtitle: modelData.subtitle
          sectionKey: modelData.key
          on: modelData.on
          knobs: modelData.knobs
          knobSize: v.t.px(52)
          pendingToggle: v.app.isBusy("fx:" + modelData.key)
          onToggled: v.app.fxToggle(modelData.key, !modelData.on)
          onKnobChanged: function(key, value) { v.app.fxSet(modelData.key, key, value) }
        }
      }
    }
  }

  // ================================================================ IRs
  Card {
    t: v.t
    Layout.fillWidth: true
    title: "Impulse responses — pedal"
    icon: v.t.icon("folder")
    subtitle: "8 slots · reading takes ≈20 s · writing always backs up all 8 first"
    actions: [
      StudioButton { t: v.t; compact: true; icon: v.t.icon("refresh"); text: v.app.irs ? "Re-read" : "Read slots"; busy: v.app.isBusy("irs"); enabled: v.app.pedalOn || v.app.demo; onClicked: v.app.loadIrs() },
      StudioButton { t: v.t; compact: true; icon: v.t.icon("upload"); text: "Export all"; busy: v.app.isBusy("irexport"); enabled: v.app.pedalOn
                     tip: "Save every valid IR as a WAV in ~/Music/Guitar Studio/IRs"; onClicked: v.app.exportIrs("~/Music/Guitar Studio/IRs") }
    ]
    Flow {
      Layout.fillWidth: true
      spacing: v.t.s2
      visible: !!v.app.irs
      Repeater {
        model: v.app.irs || []
        Rectangle {
          width: v.t.px(118); height: v.t.px(58)
          radius: v.t.radiusMd
          color: v.t.surfaceSunken
          border.width: 1
          border.color: modelData.empty ? v.t.stroke : v.t.alpha(v.t.blockColor("cab_on"), 0.5)
          Column {
            anchors { left: parent.left; top: parent.top; margins: v.t.s2 }
            spacing: 1
            Text { text: "IR " + (modelData.slot + 1); color: v.t.text; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm; font.weight: Font.Bold }
            Text { text: modelData.empty ? "empty" : (modelData.valid === false ? "unreadable" : (modelData.factory ? "factory" : "user") + " · d " + Number(modelData.distance || 0).toFixed(2))
                   color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontXs }
          }
        }
      }
    }
    RowLayout {
      Layout.fillWidth: true
      spacing: v.t.s2
      StudioField { id: irFile; t: v.t; Layout.fillWidth: true; icon: v.t.icon("folder"); placeholderText: "WAV file to import (any rate; resampled to 48 kHz, 512 samples)" }
      Text { text: "to slot"; color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm }
      Segmented {
        id: irSlot
        t: v.t
        Layout.preferredWidth: v.t.px(260)
        readonly property int value: Number(current)
        current: "8"
        model: [1, 2, 3, 4, 5, 6, 7, 8].map(function(n) { return { key: String(n), label: String(n), tip: "IR slot " + n } })
        onSelected: function(k) { current = k }
      }
      StudioButton { t: v.t; text: "Dry run"; icon: v.t.icon("lab"); busy: v.app.isBusy("irpreview"); enabled: irFile.text.trim() !== "" && (v.app.pedalOn || v.app.demo)
                     tip: "Analyse the file and show what would be written. Nothing is sent to the pedal."; onClicked: v.app.previewIr(irFile.text.trim(), irSlot.value - 1) }
    }
    RowLayout {
      visible: !!v.app.irPreview
      Layout.fillWidth: true
      spacing: v.t.s3
      Text {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        color: v.t.text; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm
        text: v.app.irPreview ? "Dry run for slot " + (v.app.irPreview.slot + 1) + ": " + Object.keys(v.app.irPreview).filter(function(k) { return ["dry_run", "note", "slot", "file"].indexOf(k) < 0 })
                                .map(function(k) { return k + " " + JSON.stringify(v.app.irPreview[k]) }).join(" · ") : ""
      }
      StudioButton { t: v.t; variant: "danger"; text: "Write slot"; armed: v.app.armed === "ir"; busy: v.app.isBusy("irwrite"); onClicked: v.app.writeIr() }
      StudioButton { t: v.t; variant: "ghost"; text: "Discard"; onClicked: v.app.irPreview = null }
    }
  }
}
