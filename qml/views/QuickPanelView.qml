import QtQuick
import QtQuick.Layouts
import "../components"
import "../lib/logic.js" as L

// Quick Panel: the essentials, reachable from the bar in one click.
Item {
  id: q
  required property var app
  required property ThemeTokens t
  implicitHeight: col.implicitHeight + t.s4 * 2

  ColumnLayout {
    id: col
    anchors { left: parent.left; right: parent.right; top: parent.top; margins: q.t.s4 }
    spacing: q.t.s3

    // ---- header
    RowLayout {
      Layout.fillWidth: true
      spacing: q.t.s3
      Rectangle {
        implicitWidth: q.t.px(38); implicitHeight: implicitWidth; radius: q.t.radiusMd
        gradient: Gradient {
          GradientStop { position: 0; color: q.t.accentStrong }
          GradientStop { position: 1; color: Qt.darker(q.t.accent, 1.35) }
        }
        Text { anchors.centerIn: parent; text: q.t.icon("guitar"); color: q.t.accentText; font.family: q.t.monoFamily; font.pixelSize: q.t.px(20) }
      }
      ColumnLayout {
        spacing: 0
        Layout.fillWidth: true
        RowLayout {
          spacing: q.t.s2
          Text { text: "Guitar Studio"; color: q.t.text; font.family: q.t.sansFamily; font.pixelSize: q.t.fontLg; font.weight: Font.Bold }
          Badge { t: q.t; visible: q.app.demo; text: "demo · " + (q.app.st ? q.app.st.demo : ""); tone: q.t.warn }
        }
        Text {
          Layout.fillWidth: true
          elide: Text.ElideRight
          color: q.app.monitoring ? q.t.ok : q.t.textDim
          font.family: q.t.sansFamily
          font.pixelSize: q.t.fontSm
          text: q.app.backendError ? "Backend error: " + q.app.backendError
                : !q.app.st ? "Loading…"
                : q.app.monitoring ? "Live · " + L.transportName(q.app.confirmedTransport || (q.app.tr ? q.app.tr.selected.transport : ""))
                                     + (q.app.st.monitor.measured_latency ? " · " + q.app.st.monitor.measured_latency.ms + " ms buffer" : "")
                : "Monitoring off"
        }
      }
      StudioButton { t: q.t; focusOnClick: false; variant: "danger"; icon: q.t.icon("panic"); text: "PANIC"; compact: true
                     tip: "Stop all sound from Guitar Studio now (p)"; onClicked: q.app.panic() }
    }

    MessageBar { t: q.t; Layout.fillWidth: true; text: q.app.message; kind: q.app.messageKind; onDismissed: q.app.message = "" }

    // ---- devices
    RowLayout {
      Layout.fillWidth: true
      spacing: q.t.s2
      DeviceCard {
        t: q.t; compact: true; Layout.fillWidth: true; Layout.preferredWidth: 1
        role: "INPUT"; icon: q.t.icon("guitar")
        name: q.app.variant ? "Cube Baby" : "Cube Baby"
        status: q.app.pedalError ? "error" : q.app.pedalOn ? "ok" : "off"
        statusText: q.app.pedalError ? "error" : q.app.pedalOn ? (q.app.st.pedal.mock ? "simulated" : "connected") : "not connected"
      }
      DeviceCard {
        t: q.t; compact: true; Layout.fillWidth: true; Layout.preferredWidth: 1
        role: "OUTPUT"; icon: q.app.confirmedTransport === "bluetooth" ? q.t.icon("bluetooth") : q.t.icon("speaker")
        name: q.app.tr && q.app.tr.selected.sink ? "JBL Boombox 4" : "No JBL"
        status: q.app.tr && q.app.tr.active && q.app.tr.active.duplicates ? "error"
                : q.app.confirmedTransport ? "live" : q.app.tr && q.app.tr.selected.sink ? "ok" : "off"
        statusText: q.app.confirmedTransport ? L.transportName(q.app.confirmedTransport) + " · in use"
                    : q.app.tr && q.app.tr.selected.transport ? L.transportName(q.app.tr.selected.transport) + " ready" : "not available"
      }
    }

    // ---- presets
    RowLayout {
      Layout.fillWidth: true
      spacing: q.t.s2
      visible: !!q.app.variant
      Repeater {
        model: ["A", "B", "C"]
        PresetCard {
          t: q.t
          focusOnClick: false
          Layout.fillWidth: true
          Layout.preferredWidth: 1
          implicitHeight: q.t.px(70)
          slot: modelData
          name: q.app.slotName(modelData)
          detail: L.presetDetail(q.app.values(modelData), q.app.typeLabels)
          editTarget: q.app.slot === modelData
          edited: q.app.isEdited(modelData)
          onClicked: q.app.selectSlot(modelData)
        }
      }
    }

    // ---- monitoring
    Card {
      t: q.t
      Layout.fillWidth: true
      title: "Monitoring"
      icon: q.t.icon("headphones")
      highlight: q.app.monitoring
      RowLayout {
        Layout.fillWidth: true
        spacing: q.t.s4
        PowerButton {
          t: q.t
          focusOnClick: false
          on: q.app.monitoring
          busy: q.app.isBusy("monitor")
          tip: q.app.monitoring ? "Stop monitoring (fade out) · space" : "Start monitoring: muted start, ramped, capped at " + q.app.volumeCap + "% · space"
          onClicked: q.app.toggleMonitor()
        }
        EffectKnob {
          t: q.t
          focusOnClick: false
          diameter: q.t.px(76)
          label: "Volume"
          unit: "%"
          to: q.app.volumeCap
          value: q.app.volume
          pending: q.app.pendingVolume !== null
          arcColor: q.t.accent
          tip: "Monitoring volume, hard-capped at " + q.app.volumeCap + "% (safe mode). Scroll, drag or ←/→."
          onChangeRequested: function(v) { q.app.setVolume(v) }
        }
        ColumnLayout {
          Layout.fillWidth: true
          spacing: q.t.s1
          LevelMeter {
            t: q.t
            Layout.fillWidth: true
            implicitHeight: q.t.px(14)
            active: !!q.app.level
            db: q.app.level ? q.app.level.peak_db : -90
            clipping: !!(q.app.level && q.app.level.clip_hold)
          }
          Text {
            color: q.app.level && q.app.level.clip_hold ? q.t.danger : q.t.textDim
            font.family: q.t.monoFamily; font.pixelSize: q.t.fontXs
            text: q.app.level ? (q.app.level.clip_hold ? "CLIP · " : "") + q.app.level.peak_db + " dBFS" + (q.app.demo ? "  (demo)" : "")
                  : q.app.pedalOn || q.app.monitoring ? "waiting for signal…" : "no input"
          }
          Text {
            color: q.t.textFaint
            font.family: q.t.sansFamily; font.pixelSize: q.t.fontXs
            text: "cap " + q.app.volumeCap + "% · profile " + (q.app.st ? q.app.st.profile : "")
          }
        }
      }
    }

    TransportSwitch {
      t: q.t
      focusOnClick: false
      Layout.fillWidth: true
      large: false
      preference: q.app.tr ? q.app.tr.preference : "auto"
      pending: q.app.pendingTransport
      usbAvailable: !!(q.app.tr && q.app.tr.available.usb)
      btAvailable: !!(q.app.tr && q.app.tr.available.bluetooth)
      confirmed: q.app.confirmedTransport
      duplicate: !!(q.app.tr && q.app.tr.active && q.app.tr.active.duplicates)
      onRequested: function(m) { q.app.setTransport(m) }
    }

    RowLayout {
      Layout.fillWidth: true
      spacing: q.t.s2
      StudioButton {
        t: q.t; focusOnClick: false; Layout.fillWidth: true; variant: "primary"; icon: q.t.icon("expand"); text: "Open Studio"
        tip: "Full editor: effect chain, tone library, practice, JBL lab, settings (s)"
        onClicked: q.app.openStudio(null)
      }
      StudioButton { t: q.t; focusOnClick: false; icon: q.t.icon("tuner"); tip: "Tuner"; onClicked: { q.app.tunerOn = true; q.app.openStudio(2) } }
      StudioButton { t: q.t; focusOnClick: false; icon: q.t.icon("jbl"); tip: "JBL & Latency Lab"; onClicked: q.app.openStudio(3) }
    }
    Text {
      Layout.fillWidth: true
      horizontalAlignment: Text.AlignHCenter
      color: q.t.textFaint
      font.family: q.t.monoFamily
      font.pixelSize: q.t.fontXs
      text: "space monitor · ←→ volume · a/b/c slot · s studio · p panic"
      elide: Text.ElideRight
    }
  }
}
