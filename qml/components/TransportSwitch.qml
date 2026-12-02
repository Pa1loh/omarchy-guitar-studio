import QtQuick
import QtQuick.Layouts

// USB-C / Bluetooth / Auto output switch with per-transport availability LEDs and the transport
// that PipeWire links *confirm* is in use (never assumed from the request).
ColumnLayout {
  id: ts
  property ThemeTokens t
  property string preference: "auto"         // usb | bluetooth | auto
  property string pending: ""                // requested, not yet confirmed
  property bool usbAvailable: false
  property bool btAvailable: false
  property string usbDetail: ""
  property string btDetail: ""
  property string confirmed: ""              // transport read back from PipeWire links ("" = not routed)
  property bool duplicate: false
  property bool large: true
  property bool focusOnClick: true
  signal requested(string mode)
  spacing: t.s2

  Segmented {
    t: ts.t
    Layout.fillWidth: true
    large: ts.large
    focusOnClick: ts.focusOnClick
    current: ts.preference
    pendingKey: ts.pending
    model: [
      { key: "usb", label: "USB-C", icon: ts.t.icon("usb"), hint: ts.usbAvailable ? "ready" : "not present",
        tip: "Digital PCM over the USB-C cable (lowest latency)" },
      { key: "bluetooth", label: "Bluetooth", icon: ts.t.icon("bluetooth"), hint: ts.btAvailable ? "ready" : "not connected",
        tip: "A2DP; adds codec + radio buffering (best for backing tracks)" },
      { key: "auto", label: "Auto", icon: ts.t.icon("auto"), hint: "USB-C first",
        tip: "Use USB-C when present, Bluetooth otherwise; switches live with a volume ramp" }
    ]
    onSelected: function(k) { ts.requested(k) }
  }
  RowLayout {
    Layout.fillWidth: true
    spacing: ts.t.s4
    StatusIndicator { t: ts.t; level: ts.usbAvailable ? "ok" : "off"; label: "USB-C"; detail: ts.usbDetail }
    StatusIndicator { t: ts.t; level: ts.btAvailable ? "ok" : "off"; label: "Bluetooth"; detail: ts.btDetail }
    Item { Layout.fillWidth: true }
    Badge {
      t: ts.t
      visible: ts.confirmed !== "" || ts.duplicate
      text: ts.duplicate ? "duplicate route" : "in use: " + (ts.confirmed === "usb" ? "USB-C" : ts.confirmed)
      tone: ts.duplicate ? ts.t.danger : ts.t.ok
    }
  }
}
