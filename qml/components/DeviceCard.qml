import QtQuick
import QtQuick.Layouts

// Input / output device tile: icon, role, name, LED status, detail lines and badges.
Rectangle {
  id: d
  property ThemeTokens t
  property string role: "INPUT"
  property string icon: ""
  property string name: ""
  property string status: "off"            // StatusIndicator level
  property string statusText: ""
  property var details: []                 // [string]
  property var badges: []                  // [{ text, tone }]
  property bool compact: false
  default property alias extra: extraCol.data

  implicitWidth: t.px(compact ? 180 : 260)
  implicitHeight: col.implicitHeight + t.s4 * 2
  radius: t.radiusLg
  color: t.surface
  border.width: 1
  border.color: status === "ok" || status === "live" ? t.alpha(t.ok, 0.35) : status === "error" ? t.alpha(t.danger, 0.5) : t.stroke

  ColumnLayout {
    id: col
    anchors { left: parent.left; right: parent.right; top: parent.top; margins: d.t.s4 }
    spacing: d.t.s2
    RowLayout {
      spacing: d.t.s3
      Rectangle {
        implicitWidth: d.t.px(d.compact ? 32 : 40); implicitHeight: implicitWidth
        radius: d.t.radiusMd
        color: d.t.alpha(d.status === "off" ? d.t.text : d.t.accent, d.status === "off" ? 0.06 : 0.16)
        Text {
          anchors.centerIn: parent
          text: d.icon
          font.family: d.t.monoFamily
          font.pixelSize: d.t.px(d.compact ? 17 : 21)
          color: d.status === "off" ? d.t.textFaint : d.t.accent
        }
      }
      ColumnLayout {
        spacing: 1
        Layout.fillWidth: true
        Text {
          text: d.role
          color: d.t.textFaint
          font.family: d.t.sansFamily
          font.pixelSize: d.t.fontXs
          font.weight: Font.Bold
          font.letterSpacing: d.t.trackingCaps
        }
        Text {
          Layout.fillWidth: true
          text: d.name
          color: d.t.text
          font.family: d.t.sansFamily
          font.pixelSize: d.compact ? d.t.fontMd : d.t.fontLg
          font.weight: Font.DemiBold
          elide: Text.ElideRight
        }
      }
    }
    StatusIndicator { t: d.t; level: d.status; label: d.statusText; Layout.fillWidth: true }
    Repeater {
      model: d.compact ? [] : d.details
      Text {
        Layout.fillWidth: true
        text: modelData
        color: d.t.textDim
        font.family: d.t.sansFamily
        font.pixelSize: d.t.fontSm
        elide: Text.ElideRight
      }
    }
    Flow {
      Layout.fillWidth: true
      visible: d.badges.length > 0
      spacing: d.t.s1
      Repeater { model: d.badges; Badge { t: d.t; text: modelData.text; tone: modelData.tone || d.t.accent } }
    }
    ColumnLayout { id: extraCol; Layout.fillWidth: true; spacing: d.t.s2 }
  }
}
