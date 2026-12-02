import QtQuick
import QtQuick.Layouts

// Feedback line for the last action. kind: info | ok | error | busy | warn
Rectangle {
  id: m
  property ThemeTokens t
  property string text: ""
  property string kind: "info"
  signal dismissed()
  visible: text !== ""
  implicitHeight: visible ? Math.max(t.px(34), lab.implicitHeight + t.s2 * 2) : 0
  radius: t.radiusMd
  readonly property color tone: kind === "ok" ? t.ok : kind === "error" ? t.danger : kind === "warn" ? t.warn : t.accent
  color: t.alpha(tone, 0.12)
  border.width: 1
  border.color: t.alpha(tone, 0.4)
  RowLayout {
    anchors { fill: parent; leftMargin: m.t.s3; rightMargin: m.t.s2 }
    spacing: m.t.s2
    Text {
      text: m.kind === "ok" ? m.t.icon("check") : m.kind === "error" ? m.t.icon("alert") : m.kind === "busy" ? m.t.icon("refresh") : m.t.icon("info")
      color: m.tone
      font.family: m.t.monoFamily
      font.pixelSize: m.t.fontMd
      RotationAnimator on rotation { running: m.kind === "busy"; from: 0; to: 360; duration: 900; loops: Animation.Infinite }
    }
    Text {
      id: lab
      Layout.fillWidth: true
      text: m.text
      color: m.t.text
      wrapMode: Text.Wrap
      maximumLineCount: 3
      elide: Text.ElideRight
      font.family: m.t.sansFamily
      font.pixelSize: m.t.fontSm
    }
    Text {
      text: m.t.icon("close")
      color: m.t.textFaint
      font.family: m.t.monoFamily
      font.pixelSize: m.t.fontMd
      MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor; onClicked: m.dismissed() }
    }
  }
}
