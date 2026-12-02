import QtQuick
import QtQuick.Controls

// Primary / secondary / ghost / danger button with icon, visible keyboard focus, tooltip and a
// busy state. `armed` renders the second step of a two-press confirmation.
FocusScope {
  id: b
  property ThemeTokens t
  property string text: ""
  property string icon: ""
  property string variant: "secondary"   // primary | secondary | ghost | danger | toggle
  property bool checked: false
  property bool armed: false
  property bool busy: false
  property bool compact: false
  property string tip: ""
  signal clicked()

  activeFocusOnTab: true
  property bool focusOnClick: true          // false inside the bar popup, whose key catcher owns focus
  implicitHeight: compact ? t.px(28) : t.controlHeight
  implicitWidth: Math.max(implicitHeight, row.implicitWidth + (text ? t.s4 * 2 : t.s2 * 2))
  opacity: enabled ? 1 : t.disabledOpacity
  Accessible.role: Accessible.Button
  Accessible.name: text || tip

  readonly property color fill: {
    if (armed || variant === "danger") return mouse.pressed ? Qt.darker(t.danger, 1.2) : (mouse.containsMouse ? Qt.lighter(t.danger, 1.08) : t.danger)
    if (variant === "primary" || (variant === "toggle" && checked))
      return mouse.pressed ? Qt.darker(t.accent, 1.15) : (mouse.containsMouse ? t.accentStrong : t.accent)
    if (variant === "ghost") return mouse.pressed ? t.pressed : (mouse.containsMouse ? t.hover : "transparent")
    return mouse.pressed ? t.pressed : (mouse.containsMouse ? t.surfaceRaised : t.alpha(t.text, 0.05))
  }
  readonly property color ink: (armed || variant === "danger" || variant === "primary" || (variant === "toggle" && checked))
                               ? t.accentText : t.text

  Rectangle {
    id: bg
    anchors.fill: parent
    radius: t.radiusSm
    color: b.fill
    border.width: b.variant === "secondary" && !b.checked ? 1 : 0
    border.color: t.stroke
    Behavior on color { ColorAnimation { duration: t.fast } }
  }
  Rectangle {                                     // focus ring (keyboard only)
    anchors.fill: parent
    anchors.margins: -3
    radius: t.radiusSm + 3
    color: "transparent"
    border.width: 2
    border.color: t.focusRing
    visible: b.activeFocus
  }
  Row {
    id: row
    anchors.centerIn: parent
    spacing: t.s2
    Text {
      id: spin
      visible: b.icon !== "" || b.busy
      text: b.busy ? t.icon("refresh") : b.icon
      font.family: t.monoFamily
      font.pixelSize: b.compact ? t.fontMd : t.fontLg
      color: b.ink
      anchors.verticalCenter: parent.verticalCenter
      RotationAnimator on rotation { running: b.busy; from: 0; to: 360; duration: 900; loops: Animation.Infinite }
      onVisibleChanged: if (!b.busy) rotation = 0
    }
    Text {
      visible: b.text !== ""
      text: b.armed ? "Confirm" : b.text
      font.family: t.sansFamily
      font.pixelSize: b.compact ? t.fontSm : t.fontMd
      font.weight: Font.DemiBold
      color: b.ink
      anchors.verticalCenter: parent.verticalCenter
    }
  }
  MouseArea {
    id: mouse
    anchors.fill: parent
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onClicked: { if (b.focusOnClick) b.forceActiveFocus(); if (!b.busy) b.clicked() }
  }
  Keys.onReturnPressed: if (!busy) clicked()
  Keys.onSpacePressed: if (!busy) clicked()
  ToolTip.visible: tip !== "" && mouse.containsMouse
  ToolTip.delay: 500
  ToolTip.text: tip
}
