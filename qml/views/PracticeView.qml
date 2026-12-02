import QtQuick
import QtQuick.Layouts
import "../components"
import "../lib/logic.js" as L

// Practice: tuner, recording, metronome, backing tracks, looper (not implemented yet: shown as such).
ColumnLayout {
  id: v
  required property var app
  required property ThemeTokens t
  spacing: t.s4
  property int bpm: app.st && app.st.metronome && app.st.metronome.bpm ? app.st.metronome.bpm : 90

  RowLayout {
    Layout.fillWidth: true
    spacing: v.t.s4

    // ---- tuner
    Card {
      t: v.t
      Layout.fillWidth: true
      Layout.preferredWidth: 5
      Layout.alignment: Qt.AlignTop
      id: tunerCard
      title: "Tuner"
      icon: v.t.icon("tuner")
      subtitle: "chromatic · standard E A D G B E"
      actions: [ StudioButton { t: v.t; compact: true; variant: "toggle"; checked: v.app.tunerOn; text: v.app.tunerOn ? "On" : "Off"; onClicked: v.app.tunerOn = !v.app.tunerOn } ]
      readonly property var pitch: v.app.tuner && v.app.tuner.pitch ? v.app.tuner.pitch : null
      Item {
        Layout.fillWidth: true
        implicitHeight: v.t.px(150)
        Text {
          id: note
          anchors.horizontalCenter: parent.horizontalCenter
          anchors.top: parent.top
          text: tunerCard.pitch ? tunerCard.pitch.note : (v.app.tunerOn ? "…" : "—")
          color: tunerCard.pitch && tunerCard.pitch.in_tune ? v.t.ok : v.t.text
          font.family: v.t.sansFamily; font.pixelSize: v.t.fontHero; font.weight: Font.Black
        }
        Item {                                          // cents scale
          id: centsScale
          anchors { left: parent.left; right: parent.right; top: note.bottom; topMargin: v.t.s3 }
          height: v.t.px(30)
          readonly property real cents: tunerCard.pitch ? tunerCard.pitch.cents : 0
          Repeater {
            model: 21
            Rectangle {
              x: index / 20 * centsScale.width - width / 2
              width: 2; height: index % 5 === 0 ? centsScale.height * 0.7 : centsScale.height * 0.35
              anchors.bottom: parent.bottom
              color: index === 10 ? v.t.ok : v.t.alpha(v.t.text, 0.25)
            }
          }
          Rectangle {
            visible: !!tunerCard.pitch
            width: v.t.px(4); height: centsScale.height + v.t.s2; radius: 2
            anchors.bottom: parent.bottom
            x: centsScale.width / 2 + Math.max(-50, Math.min(50, centsScale.cents)) / 50 * centsScale.width / 2 - width / 2
            color: Math.abs(centsScale.cents) < 5 ? v.t.ok : v.t.accent
            Behavior on x { NumberAnimation { duration: 90 } }
          }
        }
        Text {
          anchors { horizontalCenter: parent.horizontalCenter; top: centsScale.bottom; topMargin: v.t.s2 }
          color: v.t.textDim; font.family: v.t.monoFamily; font.pixelSize: v.t.fontSm
          text: tunerCard.pitch ? (tunerCard.pitch.cents > 0 ? "+" : "") + tunerCard.pitch.cents + "¢ · " + tunerCard.pitch.freq + " Hz" + (v.app.demo ? " (demo)" : "")
                : v.app.tunerOn ? "play a single open string" : "turn the tuner on (needs the Cube Baby input)"
        }
      }
    }

    // ---- recording
    Card {
      t: v.t
      Layout.fillWidth: true
      Layout.preferredWidth: 4
      Layout.alignment: Qt.AlignTop
      title: "Recording"
      icon: v.t.icon("record")
      subtitle: "guitar input → WAV, 48 kHz / 24-bit"
      highlight: v.app.recording
      RowLayout {
        spacing: v.t.s4
        StudioButton {
          t: v.t
          implicitWidth: v.t.px(64); implicitHeight: v.t.px(64)
          variant: v.app.recording ? "danger" : "secondary"
          icon: v.app.recording ? v.t.icon("stop") : v.t.icon("record")
          busy: v.app.isBusy("record")
          enabled: v.app.pedalOn || v.app.recording || v.app.demo
          tip: v.app.recording ? "Stop and save the take" : "Record the Cube Baby input (no sound is played)"
          onClicked: v.app.toggleRecord()
        }
        ColumnLayout {
          spacing: 2
          Text { text: v.app.recording ? "REC " + Math.round(v.app.st.record.elapsed || 0) + " s" : "Ready"; color: v.app.recording ? v.t.danger : v.t.text
                 font.family: v.t.monoFamily; font.pixelSize: v.t.fontXl; font.weight: Font.Bold }
          Text { text: v.app.recording ? String(v.app.st.record.file || "").split("/").pop() : (v.app.pedalOn ? "input: Cube Baby" : "connect the Cube Baby to record")
                 color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm }
        }
      }
      Repeater {
        model: v.app.st && v.app.st.recordings ? v.app.st.recordings.slice(0, 4) : []
        RowLayout {
          Layout.fillWidth: true
          Text { text: v.t.icon("wave"); color: v.t.textFaint; font.family: v.t.monoFamily; font.pixelSize: v.t.fontSm }
          Text { text: String(modelData.file).split("/").pop(); color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm; elide: Text.ElideMiddle; Layout.fillWidth: true }
          Text { text: (modelData.bytes / 1048576).toFixed(1) + " MB"; color: v.t.textFaint; font.family: v.t.monoFamily; font.pixelSize: v.t.fontXs }
        }
      }
    }
  }

  RowLayout {
    Layout.fillWidth: true
    spacing: v.t.s4

    // ---- metronome
    Card {
      t: v.t
      Layout.fillWidth: true
      Layout.preferredWidth: 4
      Layout.alignment: Qt.AlignTop
      id: metroCard
      title: "Metronome"
      icon: v.t.icon("metronome")
      subtitle: "plays only when you press Start · volume capped"
      readonly property bool on: !!(v.app.st && v.app.st.metronome && v.app.st.metronome.running)
      highlight: on
      RowLayout {
        spacing: v.t.s4
        EffectKnob { t: v.t; diameter: v.t.px(72); from: 40; to: 220; step: 1; value: v.bpm; label: "BPM"; onChangeRequested: function(x) { v.bpm = x } }
        ColumnLayout {
          spacing: v.t.s2
          Row {
            spacing: v.t.s2
            Repeater {
              model: 4
              Rectangle {
                width: v.t.px(14); height: width; radius: width / 2
                color: metroCard.on && beat.index === index ? (index === 0 ? v.t.accent : v.t.text) : v.t.alpha(v.t.text, 0.12)
              }
            }
          }
          RowLayout {
            spacing: v.t.s2
            StudioButton { t: v.t; variant: "primary"; text: metroCard.on ? "Update" : "Start"; icon: v.t.icon("play"); busy: v.app.isBusy("metro"); onClicked: v.app.metronome(true, v.bpm) }
            StudioButton { t: v.t; text: "Stop"; icon: v.t.icon("stop"); enabled: metroCard.on; onClicked: v.app.metronome(false) }
          }
        }
      }
      Timer {
        id: beat
        property int index: 0
        interval: 60000 / Math.max(20, v.bpm)
        repeat: true
        running: metroCard.on
        onTriggered: index = (index + 1) % 4
      }
    }

    // ---- backing tracks
    Card {
      t: v.t
      Layout.fillWidth: true
      Layout.preferredWidth: 5
      Layout.alignment: Qt.AlignTop
      id: backCard
      title: "Backing tracks"
      icon: v.t.icon("play")
      subtitle: "files in ~/Music/Backing · opt-in playback, capped volume"
      readonly property bool playing: !!(v.app.st && v.app.st.backing && v.app.st.backing.running)
      actions: [ StudioButton { t: v.t; compact: true; icon: v.t.icon("refresh"); tip: "Rescan"; onClicked: v.app.loadBacking() },
                 StudioButton { t: v.t; compact: true; icon: v.t.icon("stop"); text: "Stop"; enabled: backCard.playing; onClicked: v.app.backingStop() } ]
      Repeater {
        model: v.app.backingFiles ? v.app.backingFiles.files.slice(0, 8) : []
        Rectangle {
          Layout.fillWidth: true
          implicitHeight: v.t.px(36)
          radius: v.t.radiusSm
          id: trackRow
          readonly property bool current: v.app.st && v.app.st.backing && v.app.st.backing.running && v.app.st.backing.file === modelData.file
          color: current ? v.t.accentSoft : (rowMa.containsMouse ? v.t.hover : "transparent")
          RowLayout {
            anchors { fill: parent; leftMargin: v.t.s2; rightMargin: v.t.s1 }
            Text { text: trackRow.current ? v.t.icon("volume") : v.t.icon("wave"); color: trackRow.current ? v.t.accent : v.t.textFaint; font.family: v.t.monoFamily; font.pixelSize: v.t.fontMd }
            Text { text: modelData.name; color: v.t.text; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm; elide: Text.ElideRight; Layout.fillWidth: true }
            StudioButton { t: v.t; compact: true; variant: "ghost"; icon: v.t.icon("play"); tip: "Play (opt-in, capped)"; onClicked: v.app.backingPlay(modelData.file) }
          }
          MouseArea { id: rowMa; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
        }
      }
      Text {
        visible: !v.app.backingFiles || !v.app.backingFiles.files.length
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        text: "No audio files yet. Put WAV/FLAC/MP3/OGG files in ~/Music/Backing and press refresh."
        color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm
      }
      RowLayout {
        Layout.fillWidth: true
        Text { text: "Volume"; color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm }
        EffectKnob { t: v.t; diameter: v.t.px(40); to: v.app.cfg.backing_cap || 20; value: v.app.cfg.backing_volume || 0; unit: ""
                     tip: "Backing volume, capped at " + (v.app.cfg.backing_cap || 20) + "%"; onChangeRequested: function(x) { v.app.backingVolume(x) } }
        Item { Layout.fillWidth: true }
      }
    }
  }

  // ---- looper (roadmap)
  Card {
    t: v.t
    Layout.fillWidth: true
    title: "Looper"
    icon: v.t.icon("loop")
    subtitle: "not implemented yet — tracked in issue #8"
    opacity: 0.6
    Text {
      Layout.fillWidth: true
      wrapMode: Text.Wrap
      text: "A looper needs sample-accurate recording and overdub inside PipeWire; it is on the roadmap and is not simulated here."
      color: v.t.textDim; font.family: v.t.sansFamily; font.pixelSize: v.t.fontSm
    }
  }
}
