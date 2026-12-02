import QtQuick

// Small uppercase pill: DEMO, ESTIMATED, EDITED, NOMINAL, MEASURED...
Rectangle {
  id: b
  property ThemeTokens t
  property string text: ""
  property color tone: t.accent
  property bool solid: false
  implicitWidth: lab.implicitWidth + t.s2 * 2
  implicitHeight: lab.implicitHeight + t.s1
  radius: height / 2
  color: solid ? tone : t.alpha(tone, 0.16)
  border.width: solid ? 0 : 1
  border.color: t.alpha(tone, 0.45)
  Text {
    id: lab
    anchors.centerIn: parent
    text: b.text.toUpperCase()
    color: b.solid ? b.t.accentText : b.tone
    font.family: b.t.sansFamily
    font.pixelSize: b.t.fontXs
    font.weight: Font.Bold
    font.letterSpacing: b.t.trackingCaps
  }
}
