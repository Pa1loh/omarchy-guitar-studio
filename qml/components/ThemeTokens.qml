import QtQuick

// Design tokens for every Guitar Studio surface: colours, type, spacing, radii, motion and states.
// Pure QtQuick (no Quickshell import) so components stay testable with qmltestrunner.
//
// mode "omarchy": derive everything from the live Omarchy theme (foreground/background/accent/urgent
//                 are bound by Panel.qml to qs.Commons.Color, so a theme switch restyles the plugin).
// mode "studio":  the demonstration theme - deep violet-black surfaces with a purple accent.
QtObject {
  id: t

  property string mode: "omarchy"
  property real scale: 1.0                       // follows Omarchy's font scale

  // ---- inputs from the Omarchy theme -------------------------------------------------------
  property color omarchyForeground: "#cdd6f4"
  property color omarchyBackground: "#11111b"
  property color omarchyAccent: "#89b4fa"
  property color omarchyUrgent: "#f38ba8"
  property string monoFamily: "monospace"
  property string sansFamily: "Noto Sans"

  readonly property bool studio: mode === "studio"

  // Accepts colors or "#rrggbb" strings (Qt.lighter(x, 1) normalises both to a color).
  function mix(a, b, k) {
    a = Qt.lighter(a, 1.0); b = Qt.lighter(b, 1.0)
    return Qt.rgba(a.r + (b.r - a.r) * k, a.g + (b.g - a.g) * k, a.b + (b.b - a.b) * k, 1)
  }
  function alpha(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }
  function luminance(c) { return 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b }

  // ---- palette ------------------------------------------------------------------------------
  readonly property color bg: studio ? "#0c0a12" : omarchyBackground
  readonly property color surface: studio ? "#15121e" : mix(omarchyBackground, omarchyForeground, 0.045)
  readonly property color surfaceRaised: studio ? "#1d1929" : mix(omarchyBackground, omarchyForeground, 0.085)
  readonly property color surfaceSunken: studio ? "#09070e" : mix(omarchyBackground, "#000000", 0.25)
  readonly property color stroke: studio ? "#2a2438" : mix(omarchyBackground, omarchyForeground, 0.14)
  readonly property color strokeStrong: studio ? "#3d3552" : mix(omarchyBackground, omarchyForeground, 0.24)

  readonly property color text: studio ? "#ece8f5" : omarchyForeground
  readonly property color textDim: studio ? "#a49cb8" : mix(omarchyForeground, omarchyBackground, 0.35)
  readonly property color textFaint: studio ? "#6c6482" : mix(omarchyForeground, omarchyBackground, 0.55)

  readonly property color accent: studio ? "#a66bff" : omarchyAccent
  readonly property color accentStrong: studio ? "#c49bff" : Qt.lighter(omarchyAccent, 1.15)
  readonly property color accentSoft: alpha(accent, 0.16)
  readonly property color accentText: luminance(accent) > 0.6 ? "#101014" : "#ffffff"

  readonly property color ok: studio ? "#3ddc97" : "#4ec98a"
  readonly property color warn: studio ? "#ffb547" : "#e5b45a"
  readonly property color danger: studio ? "#ff4d6d" : omarchyUrgent
  readonly property color info: studio ? "#5ab8ff" : mix(omarchyAccent, "#5ab8ff", 0.5)
  readonly property color off: alpha(text, 0.18)

  // Per-block identity colours (LEDs and knob arcs), muted to sit on dark surfaces.
  readonly property var blockColors: ({
    "amp_on": studio ? "#ff8a3d" : mix(omarchyAccent, "#ff8a3d", 0.65),
    "cab_on": studio ? "#e7c75f" : mix(omarchyAccent, "#e7c75f", 0.65),
    "mod_on": studio ? "#53d6ff" : mix(omarchyAccent, "#53d6ff", 0.65),
    "tone_on": studio ? "#7ee081" : mix(omarchyAccent, "#7ee081", 0.65),
    "ir_on": studio ? "#e7c75f" : mix(omarchyAccent, "#e7c75f", 0.65),
    "amb_on": studio ? "#b48cff" : mix(omarchyAccent, "#b48cff", 0.65),
    "": accent,
    "gate": "#8fa3bf", "drive": "#ff8a3d", "eq": "#7ee081", "cab": "#e7c75f",
    "delay": "#53d6ff", "reverb": "#b48cff"
  })
  function blockColor(key) { return blockColors[key] !== undefined ? blockColors[key] : accent }

  // VU meter zones
  readonly property color meterLow: ok
  readonly property color meterMid: warn
  readonly property color meterHigh: danger

  // ---- interaction states ------------------------------------------------------------------
  readonly property color hover: alpha(text, 0.06)
  readonly property color pressed: alpha(text, 0.11)
  readonly property color focusRing: accentStrong
  readonly property real disabledOpacity: 0.38

  // ---- type --------------------------------------------------------------------------------
  function px(n) { return Math.round(n * scale) }
  readonly property int fontXs: px(10)
  readonly property int fontSm: px(11)
  readonly property int fontMd: px(13)
  readonly property int fontLg: px(15)
  readonly property int fontXl: px(19)
  readonly property int fontXxl: px(26)
  readonly property int fontHero: px(44)
  readonly property real trackingCaps: 1.2           // letter spacing for small-caps labels

  // ---- space / shape / motion ----------------------------------------------------------------
  readonly property int s1: px(4)
  readonly property int s2: px(8)
  readonly property int s3: px(12)
  readonly property int s4: px(16)
  readonly property int s5: px(24)
  readonly property int s6: px(32)
  readonly property int radiusSm: px(6)
  readonly property int radiusMd: px(10)
  readonly property int radiusLg: px(14)
  readonly property int controlHeight: px(32)
  readonly property int fast: 120
  readonly property int normal: 200
  readonly property int slow: 320

  // Material Design icons from the Nerd Font (consistent single icon family).
  readonly property var icons: ({
    "guitar": "\u{f02c4}", "speaker": "\u{f04c3}", "bluetooth": "\u{f00af}", "usb": "\u{f0553}",
    "auto": "\u{f0aee}", "power": "\u{f0425}", "panic": "\u{f0029}", "mic": "\u{f036c}",
    "headphones": "\u{f02cb}", "record": "\u{f044a}", "stop": "\u{f04db}", "play": "\u{f040a}",
    "metronome": "\u{f07da}", "tuner": "\u{f062e}", "library": "\u{f125f}", "studio": "\u{f066a}",
    "practice": "\u{f0387}", "settings": "\u{f0493}", "dev": "\u{f0169}", "jbl": "\u{f071f}",
    "star": "\u{f04ce}", "starOff": "\u{f04d2}", "search": "\u{f0349}", "spark": "\u{f0674}",
    "backup": "\u{f0193}", "save": "\u{f0193}", "undo": "\u{f054c}", "expand": "\u{f0616}",
    "close": "\u{f0156}", "check": "\u{f012c}", "alert": "\u{f0026}", "info": "\u{f02fc}",
    "battery": "\u{f0079}", "lab": "\u{f0093}", "chip": "\u{f061a}", "wave": "\u{f147d}",
    "loop": "\u{f0456}", "folder": "\u{f024b}", "download": "\u{f01da}", "upload": "\u{f0552}",
    "chain": "\u{f0337}", "refresh": "\u{f0450}", "demo": "\u{f0668}", "latency": "\u{f13ab}",
    "volume": "\u{f057e}", "pick": "\u{f02c5}", "fire": "\u{f0238}", "dashboard": "\u{f056e}", "mute": "\u{f0581}", "arrow": "\u{f0142}"
  })
  function icon(name) { return icons[name] || "" }
}
