import QtQuick
import QtQuick.Controls.Basic as B

// Themed single-line text input with a leading icon.
B.TextField {
  id: f
  property ThemeTokens t
  property string icon: ""
  implicitHeight: t.controlHeight + t.px(4)
  leftPadding: icon ? t.px(34) : t.s3
  rightPadding: t.s3
  color: t.text
  placeholderTextColor: t.textFaint
  selectionColor: t.accent
  selectedTextColor: t.accentText
  font.family: t.sansFamily
  font.pixelSize: t.fontMd
  background: Rectangle {
    radius: f.t.radiusMd
    color: f.t.surfaceSunken
    border.width: f.activeFocus ? 2 : 1
    border.color: f.activeFocus ? f.t.focusRing : f.t.stroke
    Text {
      visible: f.icon !== ""
      anchors { left: parent.left; leftMargin: f.t.s3; verticalCenter: parent.verticalCenter }
      text: f.icon
      color: f.t.textFaint
      font.family: f.t.monoFamily
      font.pixelSize: f.t.fontMd
    }
  }
}
