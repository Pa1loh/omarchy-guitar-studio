import QtQuick

// Segmented VU meter (dBFS). Green up to -12, amber to -3, red above; peak-hold segment and a
// clip LED. `active: false` draws an idle meter (no signal source) instead of a fake level.
Item {
  id: m
  property ThemeTokens t
  property real db: -90                 // current peak dBFS
  property real floorDb: -60
  property bool clipping: false
  property bool active: true
  property bool vertical: false
  property int segments: 24
  property real holdDb: -90
  property string label: ""

  implicitWidth: vertical ? t.px(16) : t.px(220)
  implicitHeight: vertical ? t.px(140) : t.px(12)

  readonly property real level: active ? Math.max(0, Math.min(1, (db - floorDb) / -floorDb)) : 0
  onDbChanged: { if (db > holdDb) holdDb = db; holdDecay.restart() }
  Timer { id: holdDecay; interval: 1200; onTriggered: m.holdDb = m.db }

  function zoneColor(f) {
    var d = floorDb + f * -floorDb
    return d >= -3 ? t.meterHigh : d >= -12 ? t.meterMid : t.meterLow
  }
  readonly property int holdIndex: active ? Math.floor(Math.max(0, Math.min(0.999, (holdDb - floorDb) / -floorDb)) * segments) : -1

  Grid {
    id: grid
    anchors.fill: parent
    anchors.rightMargin: m.vertical ? 0 : clipLed.width + m.t.s1
    anchors.topMargin: m.vertical ? clipLed.height + m.t.s1 : 0
    rows: m.vertical ? m.segments : 1
    columns: m.vertical ? 1 : m.segments
    spacing: Math.max(1, m.t.px(2))
    Repeater {
      model: m.segments
      Rectangle {
        readonly property int idx: m.vertical ? m.segments - 1 - index : index
        readonly property real f: (idx + 0.5) / m.segments
        readonly property bool lit: f <= m.level
        width: m.vertical ? grid.width : (grid.width - grid.spacing * (m.segments - 1)) / m.segments
        height: m.vertical ? (grid.height - grid.spacing * (m.segments - 1)) / m.segments : grid.height
        radius: Math.min(width, height) * 0.25
        color: lit || idx === m.holdIndex ? m.zoneColor(f) : m.t.alpha(m.zoneColor(f), 0.13)
        opacity: idx === m.holdIndex && !lit ? 0.75 : 1
      }
    }
  }
  Rectangle {
    id: clipLed
    width: m.vertical ? parent.width : m.t.px(10)
    height: m.vertical ? m.t.px(8) : parent.height
    radius: m.t.px(3)
    anchors.right: parent.right
    anchors.top: parent.top
    color: m.clipping ? m.t.danger : m.t.alpha(m.t.danger, 0.15)
  }
}
