// Interaction tests for the design-system components (no Quickshell needed).
// Run: QT_QPA_PLATFORM=offscreen qmltestrunner -input tests/qml -import qml
import QtQuick
import QtTest
import "../../qml/components"

Item {
  id: root
  width: 800; height: 600
  ThemeTokens { id: tk }

  EffectKnob { id: knob; t: tk; from: 0; to: 10; step: 1; value: 5; label: "Gain"; focus: true }
  SignalSpy { id: knobSpy; target: knob; signalName: "changeRequested" }

  StudioButton { id: btn; t: tk; y: 120; text: "Save" }
  SignalSpy { id: btnSpy; target: btn; signalName: "clicked" }

  Segmented { id: seg; t: tk; y: 180; width: 300; current: "b"; model: [{ key: "a", label: "A" }, { key: "b", label: "B" }, { key: "c", label: "C" }] }
  SignalSpy { id: segSpy; target: seg; signalName: "selected" }

  TransportSwitch { id: ts; t: tk; y: 240; width: 500; preference: "auto" }
  SignalSpy { id: tsSpy; target: ts; signalName: "requested" }

  PresetCard { id: narrowCard; t: tk; y: 340; width: 120; slot: "A"; name: "Clean"; edited: true; editTarget: true }

  TestCase {
    name: "Components"
    when: windowShown

    function init() { knobSpy.clear(); btnSpy.clear(); segSpy.clear(); tsSpy.clear() }

    function test_knob_keys_request_but_do_not_set() {
      knob.forceActiveFocus()
      keyClick(Qt.Key_Right)
      compare(knobSpy.count, 1)
      compare(knobSpy.signalArguments[0][0], 6)
      compare(knob.value, 5, "the knob must not change itself: the controller confirms")
    }
    function test_knob_clamps_to_range() {
      knob.value = 10
      knob.forceActiveFocus()
      keyClick(Qt.Key_Right)
      compare(knobSpy.count, 0, "no request beyond the maximum")
      knob.value = 5
    }
    function test_knob_wheel() {
      mouseWheel(knob, knob.width / 2, knob.diameter / 2, 0, 120)
      verify(knobSpy.count >= 1)
    }
    function test_button_click_and_keyboard() {
      mouseClick(btn)
      compare(btnSpy.count, 1)
      btn.forceActiveFocus()
      keyClick(Qt.Key_Space)
      compare(btnSpy.count, 2)
    }
    function test_busy_button_ignores_clicks() {
      btn.busy = true
      mouseClick(btn)
      btn.forceActiveFocus()
      keyClick(Qt.Key_Return)
      compare(btnSpy.count, 0)
      btn.busy = false
    }
    function test_segmented_keyboard() {
      seg.forceActiveFocus()
      keyClick(Qt.Key_Right)
      compare(segSpy.signalArguments[0][0], "c")
      compare(seg.current, "b", "selection is a request; the owner updates `current`")
    }
    function test_transport_switch_click() {
      mouseClick(ts, ts.width / 6, ts.height / 3)
      compare(tsSpy.count, 1)
      compare(tsSpy.signalArguments[0][0], "usb")
    }
    function test_narrow_preset_card_uses_dot() {
      verify(narrowCard.narrow)
    }
    function test_theme_tokens() {
      verify(tk.icon("panic").length > 0)
      compare(tk.mix("#000000", "#ffffff", 0.5).r.toFixed(1), "0.5")
    }
  }
}
