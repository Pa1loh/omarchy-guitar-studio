import QtQuick
import QtQuick.Layouts

// Surface container with an optional caps title, trailing actions and a body column.
Rectangle {
  id: c
  property ThemeTokens t
  property string title: ""
  property string icon: ""
  property string subtitle: ""
  property bool raised: false
  property bool highlight: false
  default property alias content: body.data
  property alias actions: actionRow.data
  property int pad: t.s4
  implicitWidth: body.implicitWidth + pad * 2
  implicitHeight: header.height + body.implicitHeight + pad * 2 + (header.visible ? t.s3 : 0)
  radius: t.radiusLg
  color: raised ? t.surfaceRaised : t.surface
  border.width: 1
  border.color: highlight ? t.alpha(t.accent, 0.7) : t.stroke
  Behavior on border.color { ColorAnimation { duration: t.normal } }

  RowLayout {
    id: header
    visible: c.title !== "" || actionRow.children.length > 0
    height: visible ? Math.max(t.px(22), actionRow.implicitHeight) : 0
    anchors { left: parent.left; right: parent.right; top: parent.top; margins: c.pad }
    spacing: t.s2
    Text {
      visible: c.icon !== ""
      text: c.icon
      color: c.t.accent
      font.family: c.t.monoFamily
      font.pixelSize: c.t.fontLg
    }
    Text {
      text: c.title.toUpperCase()
      color: c.t.textDim
      font.family: c.t.sansFamily
      font.pixelSize: c.t.fontSm
      font.weight: Font.Bold
      font.letterSpacing: c.t.trackingCaps
    }
    Text {
      visible: c.subtitle !== ""
      text: c.subtitle
      color: c.t.textFaint
      font.family: c.t.sansFamily
      font.pixelSize: c.t.fontSm
      elide: Text.ElideRight
      Layout.fillWidth: true
    }
    Item { Layout.fillWidth: c.subtitle === "" }
    Row { id: actionRow; spacing: c.t.s2 }
  }
  ColumnLayout {
    id: body
    anchors { left: parent.left; right: parent.right; top: header.visible ? header.bottom : parent.top
              topMargin: header.visible ? c.t.s3 : c.pad; leftMargin: c.pad; rightMargin: c.pad }
    spacing: c.t.s3
  }
}
