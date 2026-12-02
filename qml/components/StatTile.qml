import QtQuick
import QtQuick.Layouts

// A measured / nominal number with unit and caption. `kind` labels its provenance.
Rectangle {
  id: s
  property ThemeTokens t
  property string caption: ""
  property string value: "—"
  property string unit: ""
  property string kind: ""                // "measured" | "nominal" | "estimate" | ""
  property color tone: t.text
  implicitWidth: Math.max(t.px(96), col.implicitWidth + t.s3 * 2)
  implicitHeight: col.implicitHeight + t.s3 * 2
  radius: t.radiusMd
  color: t.surfaceSunken
  border.width: 1
  border.color: t.stroke
  ColumnLayout {
    id: col
    anchors { left: parent.left; right: parent.right; top: parent.top; margins: s.t.s3 }
    spacing: 2
    Text {
      text: s.caption.toUpperCase()
      color: s.t.textFaint
      font.family: s.t.sansFamily
      font.pixelSize: s.t.fontXs
      font.weight: Font.Bold
      font.letterSpacing: s.t.trackingCaps
    }
    Row {
      spacing: 3
      Text { text: s.value; color: s.tone; font.family: s.t.monoFamily; font.pixelSize: s.t.fontXl; font.weight: Font.DemiBold }
      Text { text: s.unit; color: s.t.textDim; font.family: s.t.sansFamily; font.pixelSize: s.t.fontSm; anchors.baseline: parent.children[0].baseline }
    }
    Text {
      visible: s.kind !== ""
      text: s.kind
      color: s.kind === "measured" ? s.t.ok : s.t.textFaint
      font.family: s.t.sansFamily
      font.pixelSize: s.t.fontXs
    }
  }
}
