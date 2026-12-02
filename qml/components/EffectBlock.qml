import QtQuick
import QtQuick.Layouts

// A pedal-style effect block in the signal chain: LED + name (click to toggle), knobs below.
// `knobs`: [{ key, label, value, max, display?, note? }]. Knob changes are reported upward with
// knobChanged(key, value); the owner binds every change to its preset slot.
Rectangle {
  id: b
  property ThemeTokens t
  property string title: ""
  property string subtitle: ""
  property string sectionKey: ""
  property bool on: true
  property bool toggleable: true
  property bool pendingToggle: false
  property var knobs: []
  property var pendingKeys: ({})
  property string selectedKey: ""
  property int knobSize: t.px(58)
  readonly property color tone: t.blockColor(sectionKey)
  signal toggled()
  signal knobChanged(string key, real value)
  signal knobFocused(string key)

  implicitWidth: Math.max(t.px(150), knobRow.implicitWidth + t.s3 * 2)
  implicitHeight: head.height + Math.max(knobRow.implicitHeight, t.px(40)) + t.s3 * 3
  radius: t.radiusLg
  color: on ? t.surfaceRaised : t.surface
  border.width: 1
  border.color: on ? t.alpha(tone, 0.55) : t.stroke
  Behavior on border.color { ColorAnimation { duration: t.normal } }

  Rectangle {                                    // top accent bar
    anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: b.t.s3; rightMargin: b.t.s3 }
    height: 2; radius: 1
    color: b.tone
    opacity: b.on ? 0.9 : 0.15
  }
  RowLayout {
    id: head
    anchors { left: parent.left; right: parent.right; top: parent.top; margins: b.t.s3 }
    height: b.t.px(24)
    spacing: b.t.s2
    Rectangle {                                  // LED
      implicitWidth: b.t.px(10); implicitHeight: implicitWidth; radius: width / 2
      color: b.on ? b.tone : b.t.off
      border.width: b.pendingToggle ? 2 : 0
      border.color: b.t.text
      Rectangle {
        anchors.centerIn: parent
        width: parent.width * 2.2; height: width; radius: width / 2
        color: b.tone
        opacity: b.on ? 0.25 : 0
        Behavior on opacity { NumberAnimation { duration: b.t.normal } }
      }
    }
    ColumnLayout {
      spacing: 0
      Layout.fillWidth: true
      Text {
        text: b.title.toUpperCase()
        color: b.on ? b.t.text : b.t.textDim
        font.family: b.t.sansFamily
        font.pixelSize: b.t.fontSm
        font.weight: Font.Black
        font.letterSpacing: b.t.trackingCaps
        elide: Text.ElideRight
        Layout.fillWidth: true
      }
      Text {
        visible: b.subtitle !== ""
        text: b.subtitle
        color: b.t.textFaint
        font.family: b.t.sansFamily
        font.pixelSize: b.t.fontXs
        elide: Text.ElideRight
        Layout.fillWidth: true
      }
    }
    MouseArea {
      enabled: b.toggleable
      Layout.preferredWidth: b.t.px(28); Layout.fillHeight: true
      cursorShape: Qt.PointingHandCursor
      onClicked: b.toggled()
      Text {
        anchors.centerIn: parent
        visible: b.toggleable
        text: b.t.icon("power")
        font.family: b.t.monoFamily
        font.pixelSize: b.t.fontMd
        color: b.on ? b.tone : b.t.textFaint
      }
    }
  }
  Row {
    id: knobRow
    anchors { top: head.bottom; topMargin: b.t.s3; horizontalCenter: parent.horizontalCenter }
    spacing: b.t.s2
    Repeater {
      model: b.knobs
      EffectKnob {
        t: b.t
        diameter: b.knobSize
        value: modelData.value
        from: modelData.from !== undefined ? modelData.from : 0
        to: modelData.max
        step: modelData.step || 1
        label: modelData.label
        displayText: modelData.display || ""
        arcColor: b.tone
        enabled: b.on
        selected: b.selectedKey === modelData.key
        pending: !!b.pendingKeys[modelData.key]
        tip: modelData.note || ""
        onChangeRequested: function(v) { b.knobChanged(modelData.key, v) }
        onActiveFocusChanged: if (activeFocus) b.knobFocused(modelData.key)
      }
    }
  }
  Text {
    visible: b.knobs.length === 0
    anchors { top: head.bottom; topMargin: b.t.s3; horizontalCenter: parent.horizontalCenter }
    text: b.on ? "on" : "bypassed"
    color: b.t.textFaint
    font.family: b.t.sansFamily
    font.pixelSize: b.t.fontSm
  }
}
