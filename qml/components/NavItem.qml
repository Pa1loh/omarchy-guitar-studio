import QtQuick
import QtQuick.Controls

// Sidebar navigation entry (Studio window).
FocusScope {
  id: n
  property ThemeTokens t
  property string icon: ""
  property string text: ""
  property string shortcut: ""
  property bool current: false
  signal clicked()
  activeFocusOnTab: true
  implicitWidth: t.px(176)
  implicitHeight: t.px(40)
  Accessible.role: Accessible.PageTab
  Accessible.name: text
  Rectangle {
    anchors.fill: parent
    radius: n.t.radiusMd
    color: n.current ? n.t.accentSoft : (ma.containsMouse ? n.t.hover : "transparent")
    border.width: n.activeFocus ? 2 : 0
    border.color: n.t.focusRing
  }
  Rectangle {
    visible: n.current
    width: 3; radius: 2
    anchors { left: parent.left; top: parent.top; bottom: parent.bottom; topMargin: n.t.s2; bottomMargin: n.t.s2 }
    color: n.t.accent
  }
  Row {
    anchors { left: parent.left; leftMargin: n.t.s4; verticalCenter: parent.verticalCenter }
    spacing: n.t.s3
    Text { text: n.icon; color: n.current ? n.t.accent : n.t.textDim; font.family: n.t.monoFamily; font.pixelSize: n.t.fontLg; anchors.verticalCenter: parent.verticalCenter }
    Text { text: n.text; color: n.current ? n.t.text : n.t.textDim; font.family: n.t.sansFamily; font.pixelSize: n.t.fontMd; font.weight: n.current ? Font.DemiBold : Font.Normal; anchors.verticalCenter: parent.verticalCenter }
  }
  Text {
    anchors { right: parent.right; rightMargin: n.t.s3; verticalCenter: parent.verticalCenter }
    text: n.shortcut
    color: n.t.textFaint
    font.family: n.t.monoFamily
    font.pixelSize: n.t.fontXs
  }
  MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: n.clicked() }
  Keys.onReturnPressed: clicked()
  Keys.onSpacePressed: clicked()
}
