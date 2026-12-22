"""Small widgets that follow the runtime contract of Section 14.2, for the runner tests."""

TEMPLATE = """<!doctype html>
<html><body>
<canvas id="view" width="320" height="200"></canvas>
<script>
const params = { k: 1 };
let trace = [];
function record(until) {
  trace = [];
  for (let i = 0; i <= Math.round(until * HZ); i++) {
    const t = i / HZ;
    const p = params;
    trace.push({ t, ...(SERIES) });
  }
}
window.sim = {
  play() {}, pause() {},
  reset() { params.k = 1; trace = []; },
  seek(to) { SEEK; record(to); },
  setParam(name, value) { params[name] = value; },
  getTrace() { return trace; },
  duration() { return DURATION; },
};
LOAD
</script>
</body></html>
"""


def widget(
    series: str = "{ x: p.k * t }",
    load: str = "",
    seek: str = "",
    hz: int = 20,
    duration: float = 2,
) -> str:
    return (
        TEMPLATE.replace("SERIES", series)
        .replace("LOAD", load)
        .replace("SEEK", seek)
        .replace("HZ", str(hz))
        .replace("DURATION", str(duration))
    )
