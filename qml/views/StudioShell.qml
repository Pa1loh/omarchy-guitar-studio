import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as B
import "../components"
import "../lib/logic.js" as L

// Studio window content: sidebar navigation, transport bar and the six views.
FocusScope {
  id: shell
  required property var app
  required property ThemeTokens t
  signal closeRequested()
  focus: true

  readonly property var nav: [
    { icon: t.icon("studio"), text: "Studio" }, { icon: t.icon("library"), text: "Tone Library" },
    { icon: t.icon("practice"), text: "Practice" }, { icon: t.icon("jbl"), text: "JBL" },
    { icon: t.icon("settings"), text: "Settings" }, { icon: t.icon("dev"), text: "Dev Tools" }
  ]
  function go(i) { app.studioTab = i; app.onView(i) }

  Shortcut { sequences: ["Ctrl+1"]; onActivated: shell.go(0) }
  Shortcut { sequences: ["Ctrl+2"]; onActivated: shell.go(1) }
  Shortcut { sequences: ["Ctrl+3"]; onActivated: shell.go(2) }
  Shortcut { sequences: ["Ctrl+4"]; onActivated: shell.go(3) }
  Shortcut { sequences: ["Ctrl+5"]; onActivated: shell.go(4) }
  Shortcut { sequences: ["Ctrl+6"]; onActivated: shell.go(5) }
  Shortcut { sequences: ["Ctrl+P", "Pause"]; onActivated: shell.app.panic() }
  Shortcut { sequences: ["Ctrl+M"]; onActivated: shell.app.toggleMonitor() }
  Shortcut { sequences: ["Ctrl+="]; onActivated: shell.app.setVolume(shell.app.volume + 2) }
  Shortcut { sequences: ["Ctrl+-"]; onActivated: shell.app.setVolume(shell.app.volume - 2) }
  Shortcut { sequences: ["Alt+A"]; onActivated: shell.app.selectSlot("A") }
  Shortcut { sequences: ["Alt+B"]; onActivated: shell.app.selectSlot("B") }
  Shortcut { sequences: ["Alt+C"]; onActivated: shell.app.selectSlot("C") }
  Shortcut { sequences: ["Ctrl+R", "F5"]; onActivated: { shell.app.refresh(); shell.app.onView(shell.app.studioTab) } }
  Shortcut { sequences: ["Ctrl+W"]; onActivated: shell.closeRequested() }

  Rectangle { anchors.fill: parent; color: shell.t.bg }

  RowLayout {
    anchors.fill: parent
    spacing: 0

    // ================================================================ sidebar
    Rectangle {
      Layout.fillHeight: true
      Layout.preferredWidth: shell.t.px(208)
      color: shell.t.surface
      Rectangle { anchors { right: parent.right; top: parent.top; bottom: parent.bottom } width: 1; color: shell.t.stroke }
      ColumnLayout {
        anchors { fill: parent; margins: shell.t.s4 }
        spacing: shell.t.s1
        RowLayout {
          spacing: shell.t.s3
          Layout.bottomMargin: shell.t.s4
          Rectangle {
            implicitWidth: shell.t.px(40); implicitHeight: implicitWidth; radius: shell.t.radiusMd
            gradient: Gradient {
              GradientStop { position: 0; color: shell.t.accentStrong }
              GradientStop { position: 1; color: Qt.darker(shell.t.accent, 1.35) }
            }
            Text { anchors.centerIn: parent; text: shell.t.icon("guitar"); color: shell.t.accentText; font.family: shell.t.monoFamily; font.pixelSize: shell.t.px(22) }
          }
          ColumnLayout {
            spacing: 0
            Text { text: "Guitar Studio"; color: shell.t.text; font.family: shell.t.sansFamily; font.pixelSize: shell.t.fontLg; font.weight: Font.Bold }
            Text { text: "Cube Baby Unleashed"; color: shell.t.textFaint; font.family: shell.t.sansFamily; font.pixelSize: shell.t.fontXs }
          }
        }
        Repeater {
          model: shell.nav
          NavItem {
            t: shell.t
            Layout.fillWidth: true
            icon: modelData.icon
            text: modelData.text
            shortcut: "^" + (index + 1)
            current: shell.app.studioTab === index
            onClicked: shell.go(index)
          }
        }
        Item { Layout.fillHeight: true }
        Badge { t: shell.t; visible: shell.app.demo; text: "demo data · " + (shell.app.st ? shell.app.st.demo : ""); tone: shell.t.warn; Layout.alignment: Qt.AlignHCenter }
        StudioButton {
          t: shell.t
          Layout.fillWidth: true
          implicitHeight: shell.t.px(48)
          variant: "danger"
          icon: shell.t.icon("panic")
          text: "PANIC"
          tip: "Stop monitoring, playback and every test immediately (Ctrl+P / Pause)"
          onClicked: shell.app.panic()
        }
        Text {
          Layout.alignment: Qt.AlignHCenter
          text: "v" + (shell.app.st ? shell.app.st.version : "") + " · " + (shell.t.studio ? "Studio theme" : "Omarchy theme")
          color: shell.t.textFaint
          font.family: shell.t.monoFamily
          font.pixelSize: shell.t.fontXs
        }
      }
    }

    // ================================================================ main column
    ColumnLayout {
      Layout.fillWidth: true
      Layout.fillHeight: true
      spacing: 0

      // ---- transport bar
      Rectangle {
        Layout.fillWidth: true
        Layout.preferredHeight: shell.t.px(68)
        color: shell.t.bg
        Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 1; color: shell.t.stroke }
        RowLayout {
          anchors { fill: parent; leftMargin: shell.t.s5; rightMargin: shell.t.s5 }
          spacing: shell.t.s4
          ColumnLayout {
            spacing: 0
            Text { text: shell.nav[shell.app.studioTab].text; color: shell.t.text; font.family: shell.t.sansFamily; font.pixelSize: shell.t.fontXl; font.weight: Font.Bold }
            Text {
              readonly property var errs: shell.app.st && shell.app.st.errors ? Object.keys(shell.app.st.errors) : []
              text: shell.app.backendError ? "Backend error: " + shell.app.backendError
                    : errs.length ? "Partly unavailable: " + errs.join(", ") + " (details in Dev Tools)"
                    : shell.app.monitoring ? (shell.app.confirmedTransport ? "Live monitoring · " + L.transportName(shell.app.confirmedTransport) : "Monitoring · waiting for the output") + " · editing slot " + shell.app.slot
                    : "Monitoring off · editing slot " + shell.app.slot
              color: shell.app.backendError ? shell.t.danger : errs.length ? shell.t.warn : shell.app.monitoring ? shell.t.ok : shell.t.textDim
              font.family: shell.t.sansFamily; font.pixelSize: shell.t.fontSm
            }
          }
          Item { Layout.fillWidth: true }
          StatusIndicator { t: shell.t; level: shell.app.pedalError ? "error" : shell.app.pedalOn ? "ok" : "off"; label: "Cube Baby" }
          StatusIndicator { t: shell.t; level: shell.app.confirmedTransport ? "live" : shell.app.tr && shell.app.tr.selected.sink ? "ok" : "off"
                            label: "JBL " + (shell.app.confirmedTransport ? L.transportName(shell.app.confirmedTransport) : shell.app.tr && shell.app.tr.selected.transport ? L.transportName(shell.app.tr.selected.transport) : "—") }
          StatusIndicator { t: shell.t; visible: shell.app.recording; level: "error"; pulse: true; label: "REC" }
          LevelMeter {
            t: shell.t
            implicitWidth: shell.t.px(160); implicitHeight: shell.t.px(10)
            active: !!shell.app.level
            db: shell.app.level ? shell.app.level.peak_db : -90
            clipping: !!(shell.app.level && shell.app.level.clip_hold)
          }
          EffectKnob {
            t: shell.t
            diameter: shell.t.px(40)
            label: ""
            unit: ""
            to: shell.app.volumeCap
            value: shell.app.volume
            pending: shell.app.pendingVolume !== null
            tip: "Monitoring volume (cap " + shell.app.volumeCap + "%) · Ctrl+= / Ctrl+-"
            onChangeRequested: function(v) { shell.app.setVolume(v) }
          }
          StudioButton {
            t: shell.t
            variant: shell.app.monitoring ? "toggle" : "primary"
            checked: shell.app.monitoring
            busy: shell.app.isBusy("monitor")
            icon: shell.t.icon("power")
            text: shell.app.monitoring ? "Stop" : "Monitor"
            tip: shell.app.monitoring ? "Stop monitoring with a fade-out (Ctrl+M)" : "Start monitoring: muted start, ramped, capped (Ctrl+M)"
            onClicked: shell.app.toggleMonitor()
          }
        }
      }

      MessageBar {
        t: shell.t
        Layout.fillWidth: true
        Layout.leftMargin: shell.t.s5; Layout.rightMargin: shell.t.s5; Layout.topMargin: visible ? shell.t.s3 : 0
        text: shell.app.message
        kind: shell.app.messageKind
        onDismissed: shell.app.message = ""
      }

      StackLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        currentIndex: shell.app.studioTab
        Scroller { t: shell.t; StudioView { app: shell.app; t: shell.t; width: parent.width } }
        Scroller { t: shell.t; ToneLibraryView { app: shell.app; t: shell.t; width: parent.width } }
        Scroller { t: shell.t; PracticeView { app: shell.app; t: shell.t; width: parent.width } }
        Scroller { t: shell.t; JblView { app: shell.app; t: shell.t; width: parent.width } }
        Scroller { t: shell.t; SettingsView { app: shell.app; t: shell.t; width: parent.width } }
        Scroller { t: shell.t; DevToolsView { app: shell.app; t: shell.t; width: parent.width } }
      }
    }
  }

  component Scroller: B.ScrollView {
    id: sv
    required property ThemeTokens t
    default property alias body: holder.data
    clip: true
    contentWidth: availableWidth
    B.ScrollBar.horizontal.policy: B.ScrollBar.AlwaysOff
    Item {
      id: holder
      width: sv.availableWidth
      implicitHeight: (children.length ? children[0].implicitHeight : 0) + sv.t.s4 + sv.t.s6
      // children receive `width: parent.width`; pad them
      Component.onCompleted: {
        for (let i = 0; i < children.length; i++) {
          children[i].x = sv.t.s5
          children[i].y = sv.t.s4
          children[i].width = Qt.binding(function() { return holder.width - sv.t.s5 * 2 })
        }
      }
    }
  }
}
