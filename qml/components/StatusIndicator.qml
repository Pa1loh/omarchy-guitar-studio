import QtQuick

// LED + label. state: "ok" | "warn" | "error" | "off" | "busy" | "info" | "accent"
Row {
  id: s
  property ThemeTokens t
  property string level: "off"
  property string label: ""
  property string detail: ""
  property bool pulse: level === "busy" || level === "live"
  property int ledSize: t.px(8)
  spacing: t.s2

  readonly property color ledColor: level === "ok" || level === "live" ? t.ok
                                   : level === "warn" ? t.warn
                                   : level === "error" ? t.danger
                                   : level === "info" ? t.info
                                   : level === "accent" || level === "busy" ? t.accent : t.off
  Item {
    width: s.ledSize * 1.8; height: Math.max(lab.implicitHeight, s.ledSize)
    anchors.verticalCenter: parent.verticalCenter
    Rectangle {                                    // glow
      anchors.centerIn: parent
      width: s.ledSize * 1.8; height: width; radius: width / 2
      color: s.ledColor
      opacity: s.level === "off" ? 0 : 0.22
    }
    Rectangle {
      id: led
      anchors.centerIn: parent
      width: s.ledSize; height: width; radius: width / 2
      color: s.ledColor
      SequentialAnimation on opacity {
        running: s.pulse; loops: Animation.Infinite
        NumberAnimation { to: 0.35; duration: 700; easing.type: Easing.InOutSine }
        NumberAnimation { to: 1.0; duration: 700; easing.type: Easing.InOutSine }
      }
    }
  }
  Text {
    id: lab
    visible: s.label !== ""
    text: s.label
    color: s.t.text
    font.family: s.t.sansFamily
    font.pixelSize: s.t.fontMd
    font.weight: Font.Medium
    anchors.verticalCenter: parent.verticalCenter
  }
  Text {
    visible: s.detail !== ""
    text: s.detail
    color: s.t.textDim
    font.family: s.t.sansFamily
    font.pixelSize: s.t.fontSm
    anchors.verticalCenter: parent.verticalCenter
  }
}
