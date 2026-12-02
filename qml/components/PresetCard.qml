import QtQuick
import QtQuick.Controls

// One of the pedal's three preset slots. "Edit target" (where live edits go) is deliberately
// distinct from "active on the pedal", which USB cannot report.
FocusScope {
  id: p
  property ThemeTokens t
  property string slot: "A"
  property string name: ""
  property string detail: ""
  property bool editTarget: false
  property bool edited: false
  property bool compact: false
  readonly property bool narrow: compact || width < t.px(160)   // too narrow for two badges: use a dot
  property color tone: slot === "A" ? "#ff8a3d" : slot === "B" ? "#53d6ff" : "#b48cff"
  signal clicked()

  activeFocusOnTab: true
  property bool focusOnClick: true          // false inside the bar popup, whose key catcher owns focus
  implicitWidth: compact ? t.px(96) : t.px(180)
  implicitHeight: compact ? t.px(58) : t.px(84)
  Accessible.role: Accessible.RadioButton
  Accessible.name: "Preset " + slot
  Accessible.checked: editTarget

  Rectangle {
    anchors.fill: parent
    radius: p.t.radiusMd
    color: p.editTarget ? p.t.alpha(p.tone, 0.14) : (ma.containsMouse ? p.t.surfaceRaised : p.t.surface)
    border.width: p.editTarget ? 2 : 1
    border.color: p.editTarget ? p.tone : (p.activeFocus ? p.t.focusRing : p.t.stroke)
    Behavior on color { ColorAnimation { duration: p.t.normal } }
  }
  Rectangle {                                     // slot colour strip
    width: p.t.px(4); radius: 2
    anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: p.t.s2 }
    color: p.tone
    opacity: p.editTarget ? 1 : 0.5
  }
  Text {
    id: letter
    anchors { left: parent.left; leftMargin: p.t.s4; verticalCenter: parent.verticalCenter }
    text: p.slot
    color: p.editTarget ? p.tone : p.t.text
    font.family: p.t.sansFamily
    font.pixelSize: p.compact ? p.t.fontXl : p.t.fontXxl
    font.weight: Font.Black
  }
  Column {
    visible: !p.compact
    anchors { left: letter.right; leftMargin: p.t.s3; right: parent.right; rightMargin: p.t.s3; verticalCenter: parent.verticalCenter }
    spacing: 2
    Text {
      width: parent.width
      text: p.name || ("Preset " + p.slot)
      color: p.t.text
      font.family: p.t.sansFamily
      font.pixelSize: p.t.fontMd
      font.weight: Font.DemiBold
      elide: Text.ElideRight
    }
    Text {
      width: parent.width
      text: p.detail
      color: p.t.textDim
      font.family: p.t.sansFamily
      font.pixelSize: p.t.fontSm
      elide: Text.ElideRight
    }
    Row {
      spacing: p.t.s1
      Badge { t: p.t; visible: p.editTarget; text: "editing"; tone: p.tone }
      Badge { t: p.t; visible: p.edited && !p.narrow; text: "unsaved"; tone: p.t.warn }
    }
  }
  Rectangle {                                     // compact: unsaved dot
    visible: p.narrow && p.edited
    width: p.t.px(7); height: width; radius: width / 2
    color: p.t.warn
    anchors { right: parent.right; top: parent.top; margins: p.t.s2 }
  }
  MouseArea {
    id: ma
    anchors.fill: parent
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onClicked: { if (p.focusOnClick) p.forceActiveFocus(); p.clicked() }
  }
  Keys.onReturnPressed: clicked()
  Keys.onSpacePressed: clicked()
  ToolTip.visible: ma.containsMouse
  ToolTip.delay: 700
  ToolTip.text: "Edit slot " + p.slot + ". The pedal's footswitch chooses what plays; USB cannot read or change the active preset."
}
