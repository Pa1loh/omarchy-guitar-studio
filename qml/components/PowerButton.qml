import QtQuick
import QtQuick.Controls

// Large round on/off control (monitoring). Glows when on; spinner while the backend works.
FocusScope {
  id: p
  property ThemeTokens t
  property bool on: false
  property bool busy: false
  property string onText: "LIVE"
  property string offText: "OFF"
  property string tip: ""
  property bool focusOnClick: true
  property int size: t.px(84)
  signal clicked()
  activeFocusOnTab: true
  implicitWidth: size
  implicitHeight: size
  Accessible.role: Accessible.Button
  Accessible.name: on ? "Stop monitoring" : "Start monitoring"

  Rectangle {                                    // glow
    anchors.centerIn: parent
    width: parent.width * 1.18; height: width; radius: width / 2
    color: p.t.ok
    opacity: p.on ? 0.14 : 0
    Behavior on opacity { NumberAnimation { duration: p.t.slow } }
  }
  Rectangle {
    anchors.fill: parent
    radius: width / 2
    gradient: Gradient {
      GradientStop { position: 0; color: p.on ? Qt.lighter(p.t.surfaceRaised, 1.2) : p.t.surfaceRaised }
      GradientStop { position: 1; color: p.t.surfaceSunken }
    }
    border.width: 2
    border.color: p.on ? p.t.ok : (p.activeFocus ? p.t.focusRing : (ma.containsMouse ? p.t.strokeStrong : p.t.stroke))
    Behavior on border.color { ColorAnimation { duration: p.t.normal } }
  }
  Column {
    anchors.centerIn: parent
    spacing: 0
    Text {
      anchors.horizontalCenter: parent.horizontalCenter
      text: p.busy ? p.t.icon("refresh") : p.t.icon("power")
      color: p.on ? p.t.ok : (ma.containsMouse ? p.t.text : p.t.textDim)
      font.family: p.t.monoFamily
      font.pixelSize: p.size * 0.34
      RotationAnimator on rotation { running: p.busy; from: 0; to: 360; duration: 900; loops: Animation.Infinite }
    }
    Text {
      anchors.horizontalCenter: parent.horizontalCenter
      text: p.on ? p.onText : p.offText
      color: p.on ? p.t.ok : p.t.textFaint
      font.family: p.t.sansFamily
      font.pixelSize: Math.max(p.t.fontXs, p.size * 0.12)
      font.weight: Font.Black
      font.letterSpacing: p.t.trackingCaps
    }
  }
  MouseArea {
    id: ma
    anchors.fill: parent
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onClicked: { if (p.focusOnClick) p.forceActiveFocus(); if (!p.busy) p.clicked() }
  }
  Keys.onReturnPressed: if (!busy) clicked()
  Keys.onSpacePressed: if (!busy) clicked()
  ToolTip.visible: tip !== "" && ma.containsMouse
  ToolTip.delay: 500
  ToolTip.text: tip
}
