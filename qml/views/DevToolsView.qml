import QtQuick
import QtQuick.Layouts
import "../components"

// Dev Tools: read-only engineering details kept out of the main experience.
ColumnLayout {
  id: v
  required property var app
  required property ThemeTokens t
  spacing: t.s4

  component Mono: Text {
    Layout.fillWidth: true
    color: v.t.textDim
    font.family: v.t.monoFamily
    font.pixelSize: v.t.fontXs
    elide: Text.ElideRight
  }

  Text {
    Layout.fillWidth: true
    wrapMode: Text.Wrap
    text: "Read-only engineering view. Nothing here writes to a device; no arbitrary memory access is exposed."
    color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm
  }

  RowLayout {
    Layout.fillWidth: true
    spacing: v.t.s4
    Card {
      t: v.t
      Layout.fillWidth: true
      Layout.preferredWidth: 1
      Layout.alignment: Qt.AlignTop
      title: "USB"
      icon: v.t.icon("usb")
      actions: [ StudioButton { t: v.t; compact: true; icon: v.t.icon("refresh"); busy: v.app.isBusy("dev"); onClicked: v.app.loadDev() } ]
      Repeater {
        model: v.app.dev ? v.app.dev.usb : []
        ColumnLayout {
          Layout.fillWidth: true
          spacing: 1
          Text { text: modelData.id + "  " + (modelData.product || ""); color: v.t.text; font.family: v.t.monoFamily; font.pixelSize: v.t.fontSm }
          Mono { text: "bcd " + modelData.bcdDevice + " · " + modelData.speed_mbps + " Mb/s" + (modelData.rawmidi.length ? " · rawmidi " + modelData.rawmidi.join(" ") : "") }
          Repeater { model: modelData.interfaces; Mono { text: "  #" + modelData.number + " " + modelData.class + (modelData.driver ? " (" + modelData.driver + ")" : "") } }
        }
      }
      Mono { visible: !v.app.dev; text: v.app.demo ? "not available in demo mode" : "press refresh" }
    }
    Card {
      t: v.t
      Layout.fillWidth: true
      Layout.preferredWidth: 1
      Layout.alignment: Qt.AlignTop
      title: "PipeWire & jobs"
      icon: v.t.icon("wave")
      Mono { text: v.app.dev && v.app.dev.pipewire_settings ? "clock " + JSON.stringify(v.app.dev.pipewire_settings) : "—"; wrapMode: Text.Wrap; elide: Text.ElideNone }
      Repeater { model: v.app.dev ? (v.app.dev.our_nodes || []) : []; Mono { text: "● " + modelData.name + " (" + modelData.class + ", " + modelData.state + ")" } }
      Mono { text: v.app.st && v.app.st.inputs ? "inputs " + v.app.st.inputs.length + " · outputs " + v.app.st.outputs.length : "" }
      Mono { text: "running jobs: " + (v.app.st && v.app.st.jobs && v.app.st.jobs.length ? v.app.st.jobs.map(function(j) { return j.kind }).join(", ") : "none") }
      Repeater {
        model: v.app.st && v.app.st.errors ? Object.keys(v.app.st.errors) : []
        Mono { color: v.t.danger; wrapMode: Text.Wrap; elide: Text.ElideNone; text: "⚠ " + modelData + ": " + v.app.st.errors[modelData] }
      }
      Mono { text: v.app.st && v.app.st.pedal && v.app.st.pedal.read_retries !== undefined ? "MIDI read retries (last poll): " + v.app.st.pedal.read_retries : "" }
    }
  }

  Card {
    t: v.t
    Layout.fillWidth: true
    title: "Parameter map" + (v.app.variant ? " — " + v.app.variant.name + " (chip " + v.app.variant.chip_id + ")" : "")
    icon: v.t.icon("chip")
    subtitle: "live region is write-only on the real pedal: values shown elsewhere are estimates"
    Repeater {
      model: v.app.params
      RowLayout {
        Layout.fillWidth: true
        spacing: v.t.s3
        Text { text: "0x" + ("0" + modelData.offset.toString(16)).slice(-2); color: v.t.accent; font.family: v.t.monoFamily; font.pixelSize: v.t.fontXs; Layout.preferredWidth: v.t.px(36) }
        Text { text: modelData.key; color: v.t.text; font.family: v.t.monoFamily; font.pixelSize: v.t.fontXs; Layout.preferredWidth: v.t.px(96) }
        Text { text: "0…" + modelData.max; color: v.t.textDim; font.family: v.t.monoFamily; font.pixelSize: v.t.fontXs; Layout.preferredWidth: v.t.px(56) }
        Badge { t: v.t; text: modelData.evidence; tone: modelData.evidence === "hardware" ? v.t.ok : v.t.info }
        Mono { text: modelData.note || "" }
      }
    }
    Mono { visible: !v.app.params.length; text: "connect the pedal to load its map" }
  }

  Card {
    t: v.t
    Layout.fillWidth: true
    title: "SysEx history"
    icon: v.t.icon("dev")
    actions: [ StudioButton { t: v.t; compact: true; icon: v.t.icon("refresh"); onClicked: v.app.loadDev() } ]
    Repeater {
      model: v.app.history.slice(0, 40)
      Mono {
        color: modelData.dir === "tx" ? v.t.text : v.t.textDim
        text: (modelData.dir === "tx" ? "→ " : "← ") + modelData.cmd + (modelData.bank !== undefined ? " bank " + modelData.bank + " " + modelData.addr + " len " + modelData.length : "")
              + (modelData.payload ? "  " + modelData.payload : "") + (modelData.text ? "  " + modelData.text : "") + (modelData.data ? "  " + modelData.data : "")
      }
    }
    Mono { visible: !v.app.history.length; text: "No commands yet." }
  }
}
