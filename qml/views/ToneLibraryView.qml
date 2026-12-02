import QtQuick
import QtQuick.Layouts
import "../components"
import "../lib/logic.js" as L

// Tone Library: AI Tone Studio (local rules, optional LLM) + searchable library.
ColumnLayout {
  id: v
  required property var app
  required property ThemeTokens t
  spacing: t.s4
  property string query: ""
  readonly property var tones: (app.st && app.st.tones ? app.st.tones : []).filter(function(x) { return L.toneMatches(x, v.query) })

  Card {
    t: v.t
    Layout.fillWidth: true
    title: "AI Tone Studio"
    icon: v.t.icon("spark")
    subtitle: "describe a song or a sound — only real pedal parameters are produced; preview before applying"
    RowLayout {
      Layout.fillWidth: true
      spacing: v.t.s2
      StudioField {
        id: gen
        t: v.t
        Layout.fillWidth: true
        icon: v.t.icon("spark")
        placeholderText: "e.g. Pink Floyd - Comfortably Numb solo"
        onAccepted: v.app.generateTone(text)
      }
      StudioButton { t: v.t; variant: "primary"; text: "Generate"; icon: v.t.icon("spark"); busy: v.app.isBusy("generate"); onClicked: v.app.generateTone(gen.text) }
    }
    ColumnLayout {
      visible: !!v.app.generated
      Layout.fillWidth: true
      spacing: v.t.s2
      RowLayout {
        Layout.fillWidth: true
        Text { text: v.app.generated ? v.app.generated.request : ""; color: v.t.text; font.family: v.t.sansFamily; font.pixelSize: v.t.fontLg; font.weight: Font.Bold; Layout.fillWidth: true; elide: Text.ElideRight }
        Badge { t: v.t; text: v.app.generated ? String(v.app.generated.confidence) : ""; tone: v.t.info }
        StudioButton { t: v.t; compact: true; variant: "primary"; text: "Apply to slot " + v.app.slot; onClicked: v.app.applyGenerated() }
        StudioButton { t: v.t; compact: true; text: "Save"; icon: v.t.icon("save"); onClicked: v.app.saveGenerated() }
        StudioButton { t: v.t; compact: true; variant: "ghost"; icon: v.t.icon("close"); onClicked: v.app.generated = null }
      }
      Flow {
        Layout.fillWidth: true
        spacing: v.t.s2
        Repeater {
          model: v.app.generated ? Object.keys(v.app.generated.pedal) : []
          Badge { t: v.t; text: modelData + " " + v.app.generated.pedal[modelData]; tone: v.t.accent }
        }
      }
      Text {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm
        text: v.app.generated ? (v.app.generated.notes || []).map(function(n) { return "• " + n }).join("\n") + "\n" + (v.app.generated.disclaimer || "") : ""
      }
    }
  }

  Card {
    t: v.t
    Layout.fillWidth: true
    title: "Library"
    icon: v.t.icon("library")
    subtitle: v.tones.length + " tone" + (v.tones.length === 1 ? "" : "s") + " · applying is live and volatile; Undo restores"
    StudioField { t: v.t; Layout.fillWidth: true; icon: v.t.icon("search"); placeholderText: "Search by name, artist, song, genre or tag"; onTextChanged: v.query = text }
    GridLayout {
      Layout.fillWidth: true
      columns: Math.max(1, Math.floor(width / v.t.px(300)))
      columnSpacing: v.t.s3
      rowSpacing: v.t.s3
      Repeater {
        model: v.tones
        Rectangle {
          Layout.fillWidth: true
          implicitHeight: v.t.px(96)
          radius: v.t.radiusMd
          color: ma.containsMouse ? v.t.surfaceRaised : v.t.surfaceSunken
          border.width: 1
          border.color: v.t.stroke
          MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; onDoubleClicked: v.app.applyTone(modelData.id) }
          ColumnLayout {
            anchors { fill: parent; margins: v.t.s3 }
            spacing: 2
            RowLayout {
              Layout.fillWidth: true
              Text { text: modelData.name; color: v.t.text; font.family: v.t.sansFamily; font.pixelSize: v.t.fontMd; font.weight: Font.Bold; elide: Text.ElideRight; Layout.fillWidth: true }
              Text {
                text: modelData.favorite ? v.t.icon("star") : v.t.icon("starOff")
                color: modelData.favorite ? v.t.warn : v.t.textFaint
                font.family: v.t.monoFamily; font.pixelSize: v.t.fontLg
                MouseArea { anchors.fill: parent; anchors.margins: -4; cursorShape: Qt.PointingHandCursor; onClicked: v.app.favTone(modelData) }
              }
            }
            Text { text: [modelData.artist, modelData.song, modelData.genre].filter(function(x) { return x }).join(" · ") || "—"
                   color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm; elide: Text.ElideRight; Layout.fillWidth: true }
            Item { Layout.fillHeight: true }
            RowLayout {
              Layout.fillWidth: true
              Flow {
                Layout.fillWidth: true
                spacing: v.t.s1
                clip: true
                Repeater { model: (modelData.tags || []).slice(0, 3); Badge { t: v.t; text: modelData; tone: v.t.textDim } }
              }
              StudioButton { t: v.t; compact: true; text: "Apply"; onClicked: v.app.applyTone(modelData.id); tip: "Apply to slot " + v.app.slot + " (live, not saved)" }
            }
          }
        }
      }
    }
    Text {
      visible: v.tones.length === 0
      Layout.fillWidth: true
      text: v.query ? "No tone matches “" + v.query + "”." : "No tones yet — generate one above."
      color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontMd
    }
  }
}
