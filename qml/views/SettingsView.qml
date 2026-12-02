import QtQuick
import QtQuick.Layouts
import "../components"
import "../lib/logic.js" as L

// Settings: appearance, demo mode, safety limits (read-only here), amp model labels, shortcuts.
ColumnLayout {
  id: v
  required property var app
  required property ThemeTokens t
  spacing: t.s4

  RowLayout {
    Layout.fillWidth: true
    spacing: v.t.s4
    Card {
      t: v.t
      Layout.fillWidth: true
      Layout.preferredWidth: 1
      Layout.alignment: Qt.AlignTop
      title: "Appearance"
      icon: v.t.icon("settings")
      Segmented {
        t: v.t
        Layout.fillWidth: true
        large: true
        current: v.app.cfg.ui_theme === "studio" ? "studio" : "omarchy"
        model: [{ key: "omarchy", label: "Omarchy theme", hint: "follows your desktop theme" },
                { key: "studio", label: "Studio", hint: "purple demo theme" }]
        onSelected: function(k) { v.app.setTheme(k) }
      }
      RowLayout {
        spacing: v.t.s2
        Repeater {
          model: [v.t.bg, v.t.surface, v.t.surfaceRaised, v.t.accent, v.t.ok, v.t.warn, v.t.danger, v.t.text]
          Rectangle { width: v.t.px(26); height: width; radius: v.t.radiusSm; color: modelData; border.width: 1; border.color: v.t.stroke }
        }
      }
    }
    Card {
      t: v.t
      Layout.fillWidth: true
      Layout.preferredWidth: 1
      Layout.alignment: Qt.AlignTop
      title: "Demo mode"
      icon: v.t.icon("demo")
      subtitle: "for screenshots and visual review without hardware"
      Segmented {
        t: v.t
        Layout.fillWidth: true
        current: v.app.st && v.app.st.demo ? v.app.st.demo : "off"
        model: [{ key: "off", label: "Off" }, { key: "studio", label: "Studio" }, { key: "offline", label: "Offline" },
                { key: "error", label: "Errors" }, { key: "lab", label: "Lab" }]
        onSelected: function(k) { v.app.setDemo(k === "off" ? "" : k) }
      }
      Text {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        text: "While demo mode is on, every screen is labelled DEMO, numbers are illustrative, and no command reaches the pedal, PipeWire or the speaker."
        color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm
      }
    }
  }

  Card {
    t: v.t
    Layout.fillWidth: true
    title: "Safety limits"
    icon: v.t.icon("alert")
    subtitle: "enforced by the backend, not by this screen"
    RowLayout {
      spacing: v.t.s3
      StatTile { t: v.t; caption: "Volume cap"; value: String(v.app.volumeCap); unit: "%"; tone: v.t.ok; kind: "JBL safe mode" }
      StatTile { t: v.t; caption: "Backing cap"; value: String(v.app.cfg.backing_cap || 20); unit: "%"; kind: "metronome too" }
      StatTile { t: v.t; caption: "Ramp"; value: "600"; unit: "ms"; kind: "every volume change" }
      StatTile { t: v.t; caption: "Start"; value: "muted"; kind: "links after mute" }
      Item { Layout.fillWidth: true }
    }
    Text {
      Layout.fillWidth: true
      wrapMode: Text.Wrap
      text: "Raising the cap is deliberately not a button. If you really need it: guitar-studio config volume_cap <n> --yes"
      color: v.t.textFaint; font.family: v.t.sansFamily; font.pixelSize: v.t.fontXs
    }
  }

  Card {
    t: v.t
    Layout.fillWidth: true
    title: "Amp model names"
    icon: v.t.icon("pick")
    subtitle: "the vendor never published names for the 9 TYPE values — label them by ear (issue #4)"
    GridLayout {
      Layout.fillWidth: true
      columns: 3
      columnSpacing: v.t.s3
      rowSpacing: v.t.s2
      Repeater {
        model: 9
        RowLayout {
          Layout.fillWidth: true
          spacing: v.t.s2
          Text { text: String(index); color: v.t.textDim; font.family: v.t.monoFamily; font.pixelSize: v.t.fontMd; Layout.preferredWidth: v.t.px(16) }
          StudioField {
            t: v.t
            Layout.fillWidth: true
            text: v.app.typeLabels[String(index)] || ""
            placeholderText: "Model " + index
            onAccepted: if (text.trim()) v.app.labelType(index, text.trim())
          }
        }
      }
    }
  }

  Card {
    t: v.t
    Layout.fillWidth: true
    title: "Keyboard"
    icon: v.t.icon("dashboard")
    GridLayout {
      columns: 4
      columnSpacing: v.t.s5
      rowSpacing: v.t.s1
      Repeater {
        model: [["Ctrl+1…6", "switch view"], ["Ctrl+M", "monitoring on/off"], ["Ctrl+P / Pause", "PANIC"], ["Ctrl+= / Ctrl+-", "volume"],
                ["Alt+A/B/C", "edit slot"], ["Tab / Shift+Tab", "move focus"], ["←/→ PgUp/PgDn", "turn the focused knob"], ["Ctrl+R / F5", "refresh"],
                ["Bar: space", "monitoring"], ["Bar: s", "open Studio"], ["Bar: u / l / o", "USB-C / BT / Auto"], ["Bar: p", "PANIC"]]
        RowLayout {
          spacing: v.t.s2
          Badge { t: v.t; text: modelData[0]; tone: v.t.accent }
          Text { text: modelData[1]; color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm }
        }
      }
    }
  }
}
