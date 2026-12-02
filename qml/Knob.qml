import QtQuick

// Rotary control. Mouse: drag vertically or scroll. Keyboard is handled by the panel (h/l).
Item {
  id: dial
  property real value: 0
  property real maximum: 127
  property string label: ""
  property bool selected: false
  property bool enabled: true
  property bool isSwitch: false
  property color foreground: "white"
  property color accent: "orange"
  property color dim: "gray"
  property string fontFamily: ""
  signal changeRequested(int value)

  implicitWidth: 74
  implicitHeight: 92
  opacity: enabled ? 1.0 : 0.4

  readonly property real fraction: maximum > 0 ? Math.max(0, Math.min(1, value / maximum)) : 0

  Rectangle {
    anchors.fill: parent
    radius: 10
    color: dial.selected ? Qt.rgba(dial.accent.r, dial.accent.g, dial.accent.b, 0.18) : "transparent"
    border.width: dial.selected ? 1 : 0
    border.color: dial.accent
  }

  Canvas {
    id: canvas
    width: 52; height: 52
    anchors.horizontalCenter: parent.horizontalCenter
    y: 6
    onPaint: {
      var ctx = getContext("2d")
      ctx.reset()
      var cx = width / 2, cy = height / 2, r = width / 2 - 5
      var start = Math.PI * 0.75, span = Math.PI * 1.5
      ctx.lineWidth = 5
      ctx.lineCap = "round"
      ctx.strokeStyle = Qt.rgba(dial.foreground.r, dial.foreground.g, dial.foreground.b, 0.18)
      ctx.beginPath(); ctx.arc(cx, cy, r, start, start + span); ctx.stroke()
      ctx.strokeStyle = dial.accent
      ctx.beginPath(); ctx.arc(cx, cy, r, start, start + span * dial.fraction); ctx.stroke()
      var a = start + span * dial.fraction
      ctx.strokeStyle = dial.foreground
      ctx.lineWidth = 2
      ctx.beginPath(); ctx.moveTo(cx + Math.cos(a) * (r - 11), cy + Math.sin(a) * (r - 11)); ctx.lineTo(cx + Math.cos(a) * (r + 1), cy + Math.sin(a) * (r + 1)); ctx.stroke()
    }
    Connections { target: dial; function onValueChanged() { canvas.requestPaint() } function onAccentChanged() { canvas.requestPaint() } }
    Component.onCompleted: requestPaint()
  }

  Text {
    anchors.centerIn: canvas
    text: dial.isSwitch ? (dial.value > 0 ? "ON" : "OFF") : Math.round(dial.value)
    color: dial.foreground
    font.family: dial.fontFamily
    font.pixelSize: 12
    font.bold: true
  }
  Text {
    anchors.horizontalCenter: parent.horizontalCenter
    anchors.bottom: parent.bottom
    anchors.bottomMargin: 6
    width: parent.width - 4
    horizontalAlignment: Text.AlignHCenter
    elide: Text.ElideRight
    text: dial.label
    color: dial.dim
    font.family: dial.fontFamily
    font.pixelSize: 10
  }

  MouseArea {
    anchors.fill: parent
    enabled: dial.enabled
    property real startY: 0
    property real startV: 0
    onPressed: function(m) { startY = m.y; startV = dial.value }
    onClicked: if (dial.isSwitch) dial.changeRequested(dial.value > 0 ? 0 : 1)
    onPositionChanged: function(m) {
      if (dial.isSwitch || !pressed) return
      var v = Math.round(Math.max(0, Math.min(dial.maximum, startV + (startY - m.y) / 120 * dial.maximum)))
      if (v !== Math.round(dial.value)) dial.changeRequested(v)
    }
    onWheel: function(w) {
      var step = dial.maximum > 20 ? Math.max(1, Math.round(dial.maximum / 32)) : 1
      var v = Math.max(0, Math.min(dial.maximum, Math.round(dial.value) + (w.angleDelta.y > 0 ? step : -step)))
      dial.changeRequested(v)
    }
  }
}
