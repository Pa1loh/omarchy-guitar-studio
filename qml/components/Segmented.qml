import QtQuick
import QtQuick.Controls

// Segmented control. model: [{ key, label, icon?, hint? }]. Arrow keys move the selection.
FocusScope {
  id: s
  property ThemeTokens t
  property var model: []
  property string current: ""
  property string pendingKey: ""           // requested, waiting for the backend
  property bool large: false
  signal selected(string key)

  activeFocusOnTab: true
  property bool focusOnClick: true          // false inside the bar popup, whose key catcher owns focus
  implicitHeight: large ? t.px(52) : t.controlHeight
  implicitWidth: row.implicitWidth + t.s1 * 2

  function idx() { for (let i = 0; i < model.length; i++) if (model[i].key === current) return i; return -1 }
  Keys.onLeftPressed: { var i = idx(); if (i > 0) selected(model[i - 1].key) }
  Keys.onRightPressed: { var i = idx(); if (i < model.length - 1) selected(model[i + 1].key) }

  Rectangle {
    anchors.fill: parent
    radius: t.radiusMd
    color: t.surfaceSunken
    border.width: s.activeFocus ? 2 : 1
    border.color: s.activeFocus ? t.focusRing : t.stroke
  }
  Row {
    id: row
    anchors.fill: parent
    anchors.margins: s.t.s1
    spacing: s.t.s1
    Repeater {
      model: s.model
      Rectangle {
        id: seg
        readonly property bool on: modelData.key === s.current
        readonly property bool waiting: modelData.key === s.pendingKey && !on
        width: (row.width - row.spacing * (s.model.length - 1)) / s.model.length
        height: row.height
        radius: s.t.radiusSm
        color: on ? s.t.accent : (ma.containsMouse ? s.t.hover : "transparent")
        border.width: waiting ? 1 : 0
        border.color: s.t.accent
        Behavior on color { ColorAnimation { duration: s.t.normal } }
        Column {
          anchors.centerIn: parent
          spacing: 0
          Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: s.t.s1 + 2
            Text {
              visible: !!modelData.icon
              text: modelData.icon || ""
              font.family: s.t.monoFamily
              font.pixelSize: s.large ? s.t.fontLg : s.t.fontMd
              color: seg.on ? s.t.accentText : s.t.textDim
              anchors.verticalCenter: parent.verticalCenter
            }
            Text {
              text: modelData.label
              font.family: s.t.sansFamily
              font.pixelSize: s.large ? s.t.fontMd : s.t.fontSm
              font.weight: seg.on ? Font.Bold : Font.Medium
              color: seg.on ? s.t.accentText : s.t.text
              anchors.verticalCenter: parent.verticalCenter
            }
          }
          Text {
            visible: s.large && !!modelData.hint
            anchors.horizontalCenter: parent.horizontalCenter
            text: modelData.hint || ""
            font.family: s.t.sansFamily
            font.pixelSize: s.t.fontXs
            color: seg.on ? s.t.alpha(s.t.accentText, 0.8) : s.t.textFaint
          }
        }
        MouseArea {
          id: ma
          anchors.fill: parent
          hoverEnabled: true
          cursorShape: Qt.PointingHandCursor
          onClicked: { if (s.focusOnClick) s.forceActiveFocus(); s.selected(modelData.key) }
        }
        ToolTip.visible: !!modelData.tip && ma.containsMouse
        ToolTip.delay: 500
        ToolTip.text: modelData.tip || ""
      }
    }
  }
}
