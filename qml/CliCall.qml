import QtQuick
import Quickshell.Io
import "lib/logic.js" as L

// One guitar-studio invocation at a time. Emits done(result) exactly once per start(), with
// result = { ok, data, error, cancelled } built from the exit code, stdout (JSON) and stderr.
// Success is reported only for exit code 0 + valid JSON that is not {"ok": false}.
Item {
  id: c
  readonly property bool running: proc.running || waiting
  property bool waiting: false
  property var current: null                  // the job object passed to start()
  signal done(var result, var job)

  property bool _exited: false
  property bool _out: false
  property bool _err: false
  property int _code: -1

  function start(command, job) {
    if (running) return false
    current = job || null
    _exited = false; _out = false; _err = false; _code = -1
    waiting = true
    proc.command = command
    proc.running = true
    startWatch.restart()
    return true
  }
  function _finish(force) {
    if (!waiting) return
    if (!force && !(_exited && _out && _err)) return
    waiting = false
    finishWatch.stop(); startWatch.stop()
    var res = _code === -1 && !_exited
      ? { ok: false, data: null, cancelled: false, error: "could not run guitar-studio (is it installed?)" }
      : L.parseResult(_code, outC.text, errC.text)
    var job = current
    current = null
    c.done(res, job)
  }

  Process {
    id: proc
    stdout: StdioCollector { id: outC; waitForEnd: true; onStreamFinished: { c._out = true; c._finish(false) } }
    stderr: StdioCollector { id: errC; waitForEnd: true; onStreamFinished: { c._err = true; c._finish(false) } }
    onExited: function(code, status) { c._code = code; c._exited = true; finishWatch.restart(); c._finish(false) }
  }
  // Streams normally close before/at exit; never hang the queue if a collector does not report.
  Timer { id: finishWatch; interval: 400; onTriggered: c._finish(true) }
  // The process never started (missing binary): fail instead of waiting forever.
  Timer { id: startWatch; interval: 1500; onTriggered: if (c.waiting && !proc.running && !c._exited) c._finish(true) }
}
