import QtQuick
import QtQuick.Controls
import QtQuick.Shapes

// Rotary knob: 270° track, coloured value arc, pointer, value in the centre, label below.
// Drag vertically, scroll, or focus it and use ←/→ (fine) / PgUp/PgDn (coarse). Emits
// changeRequested(value) for every step; the owner decides when to send it to hardware.
FocusScope {
  id: k
  property ThemeTokens t
  property real value: 0
  property real from: 0
  property real to: 10
  property real step: 1
  property string label: ""
  property string displayText: ""          // overrides the centre number (e.g. amp model name)
  property string unit: ""
  property color arcColor: t.accent
  property int diameter: t.px(64)
  property bool selected: false            // keyboard cursor in the parent view
  property bool pending: false             // value sent, not yet confirmed by the backend
  property string tip: ""
  signal changeRequested(real value)

  activeFocusOnTab: true
  property bool focusOnClick: true          // false inside the bar popup, whose key catcher owns focus
  implicitWidth: Math.max(diameter, lab.implicitWidth) + t.s2
  implicitHeight: diameter + lab.implicitHeight + t.s2
  opacity: enabled ? 1 : t.disabledOpacity
  Accessible.role: Accessible.Dial
  Accessible.name: label
  Accessible.description: String(value)

  readonly property real span: Math.max(1e-9, to - from)
  readonly property real frac: Math.max(0, Math.min(1, (value - from) / span))
  readonly property real angle: 135 + 270 * frac

  function request(v) {
    var q = Math.round(v / step) * step
    q = Math.max(from, Math.min(to, q))
    if (q !== value) changeRequested(q)
  }

  Item {
    id: dial
    width: k.diameter; height: k.diameter
    anchors.horizontalCenter: parent.horizontalCenter
    Rectangle {                                   // body
      anchors.centerIn: parent
      width: parent.width * 0.70; height: width; radius: width / 2
      gradient: Gradient {
        GradientStop { position: 0; color: Qt.lighter(k.t.surfaceRaised, 1.25) }
        GradientStop { position: 1; color: k.t.surfaceSunken }
      }
      border.width: 1
      border.color: k.selected || k.activeFocus ? k.t.focusRing : k.t.strokeStrong
    }
    Shape {
      anchors.fill: parent
      layer.enabled: true
      layer.samples: 4
      ShapePath {                                 // track
        strokeColor: k.t.alpha(k.t.text, 0.10)
        strokeWidth: Math.max(3, k.diameter * 0.075)
        fillColor: "transparent"
        capStyle: ShapePath.RoundCap
        PathAngleArc {
          centerX: k.diameter / 2; centerY: k.diameter / 2
          radiusX: k.diameter / 2 - k.diameter * 0.06; radiusY: radiusX
          startAngle: 135; sweepAngle: 270
        }
      }
      ShapePath {                                 // value
        strokeColor: k.arcColor
        strokeWidth: Math.max(3, k.diameter * 0.075)
        fillColor: "transparent"
        capStyle: ShapePath.RoundCap
        PathAngleArc {
          centerX: k.diameter / 2; centerY: k.diameter / 2
          radiusX: k.diameter / 2 - k.diameter * 0.06; radiusY: radiusX
          startAngle: 135; sweepAngle: Math.max(0.01, 270 * k.frac)
        }
      }
    }
    Rectangle {                                   // value marker at the end of the arc
      readonly property real r: k.diameter / 2 - k.diameter * 0.06
      width: Math.max(6, k.diameter * 0.13); height: width; radius: width / 2
      color: k.t.text
      border.width: 2
      border.color: k.arcColor
      x: k.diameter / 2 - width / 2 + Math.cos(k.angle * Math.PI / 180) * r
      y: k.diameter / 2 - height / 2 + Math.sin(k.angle * Math.PI / 180) * r
    }
    Text {
      anchors.centerIn: parent
      width: parent.width * 0.58
      horizontalAlignment: Text.AlignHCenter
      text: k.displayText !== "" ? k.displayText : (Math.round(k.value) + k.unit)
      color: k.pending ? k.t.accentStrong : k.t.text
      font.family: k.displayText !== "" ? k.t.sansFamily : k.t.monoFamily
      font.pixelSize: k.displayText !== "" ? Math.max(k.t.fontXs, k.diameter * 0.15) : Math.max(k.t.fontSm, k.diameter * 0.22)
      font.weight: Font.DemiBold
      fontSizeMode: Text.HorizontalFit
      minimumPixelSize: k.t.fontXs
      elide: Text.ElideRight
    }
    MouseArea {
      id: drag
      anchors.fill: parent
      hoverEnabled: true
      cursorShape: Qt.SizeVerCursor
      property real startY: 0
      property real startValue: 0
      onPressed: function(m) { if (k.focusOnClick) k.forceActiveFocus(); startY = m.y; startValue = k.value }
      onPositionChanged: function(m) {
        if (!pressed) return
        k.request(startValue + (startY - m.y) / (k.diameter * 1.6) * k.span)
      }
      onWheel: function(w) { k.request(k.value + (w.angleDelta.y > 0 ? k.step : -k.step)); w.accepted = true }
    }
  }
  Text {
    id: lab
    anchors.top: dial.bottom
    anchors.topMargin: k.t.s1
    anchors.horizontalCenter: parent.horizontalCenter
    text: k.label
    color: k.selected ? k.t.text : k.t.textDim
    font.family: k.t.sansFamily
    font.pixelSize: k.t.fontSm
    font.weight: k.selected ? Font.DemiBold : Font.Normal
  }
  Keys.onLeftPressed: request(value - step)
  Keys.onRightPressed: request(value + step)
  Keys.onDownPressed: function(e) { e.accepted = false }
  Keys.onUpPressed: function(e) { e.accepted = false }
  Keys.onPressed: function(e) {
    if (e.key === Qt.Key_PageUp) { request(value + span / 10); e.accepted = true }
    else if (e.key === Qt.Key_PageDown) { request(value - span / 10); e.accepted = true }
  }
  ToolTip.visible: tip !== "" && drag.containsMouse && !drag.pressed
  ToolTip.delay: 600
  ToolTip.text: tip
}
