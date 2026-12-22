"""Static scan rules (spec Sections 14.1 and 18.2): one test per forbidden pattern."""

import pytest
from sandbox.verify import static_scan

CLEAN = """<!doctype html>
<html><head><style>canvas { width: 100%; }</style></head>
<body>
<canvas id="view" width="300" height="200"></canvas>
<button onclick="toggle(event)">Play</button>
<script>
const state = { t: 0, playing: false };
function toggle(event) { state.playing = !state.playing; }
const draw = () => { document.getElementById("view").getContext("2d").fillRect(0, 0, 1, 1); };
document.querySelector("button").textContent = "Play";
window.sim = { play() {}, pause() {}, seek(t) { state.t = t; }, duration: () => 10 };
</script>
</body></html>
"""


def widget(body: str = "", script: str = "") -> str:
    return f"<!doctype html><html><body>\n{body}\n<script>\n{script}\n</script></body></html>"


def assert_rejected(html: str, words: str, line: int | None = None) -> None:
    failure = static_scan(html)
    assert failure is not None, "the widget was accepted"
    assert failure.stage == "static_scan"
    assert words in failure.message
    if line is not None:
        assert failure.line == line


def test_clean_widget_passes() -> None:
    assert static_scan(CLEAN) is None


@pytest.mark.parametrize(
    ("code", "name"),
    [
        ('fetch("/x")', "fetch"),
        ("new XMLHttpRequest()", "XMLHttpRequest"),
        ('new WebSocket("wss://x")', "WebSocket"),
        ('new EventSource("/x")', "EventSource"),
        ('navigator.sendBeacon("/x", "")', "sendBeacon"),
        ('localStorage.setItem("a", "b")', "localStorage"),
        ("sessionStorage.clear()", "sessionStorage"),
        ('indexedDB.open("a")', "indexedDB"),
        ("const c = document.cookie", "document.cookie"),
        ('eval("1")', "eval"),
        ('new Function("return 1")', "Function"),
        ('document.write("x")', "document.write"),
        ('importScripts("x.js")', "importScripts"),
        ('window["fetch"]("/x")', "fetch"),
        ('[].constructor.constructor("return 1")()', "constructor"),
    ],
)
def test_forbidden_identifier(code: str, name: str) -> None:
    assert_rejected(widget(script=code), f"Forbidden identifier: {name}", line=4)


def test_post_message_to_any_origin() -> None:
    assert_rejected(widget(script='parent.postMessage({}, "*")'), "postMessage")


def test_post_message_to_the_sender_is_allowed() -> None:
    code = 'addEventListener("message", (e) => e.source.postMessage({}, e.origin));'
    assert static_scan(widget(script=code)) is None


def test_dynamic_import() -> None:
    assert_rejected(widget(script='import("https://cdn.jsdelivr.net/npm/a@1.0.0")'), "Imports")


def test_dynamic_script_injection() -> None:
    assert_rejected(widget(script='document.createElement("script")'), "script injection")


@pytest.mark.parametrize(
    "tag",
    [
        '<script src="https://evil.example/a.js"></script>',
        '<link rel="stylesheet" href="https://evil.example/a.css">',
        '<img src="https://evil.example/a.png">',
        '<iframe src="https://evil.example/"></iframe>',
        '<object data="https://evil.example/a.swf"></object>',
        '<embed src="https://evil.example/a.swf">',
        '<script src="/local.js"></script>',
        '<script src="http://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js"></script>',
    ],
)
def test_origin_outside_allowlist(tag: str) -> None:
    assert_rejected(widget(body=tag), "outside the CDN allowlist", line=2)


@pytest.mark.parametrize(
    "src",
    [
        "https://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js",
        "https://cdnjs.cloudflare.com/ajax/libs/mathjs/13.2.0/math.min.js",
    ],
)
def test_allowlisted_cdn_passes(src: str) -> None:
    assert static_scan(widget(body=f'<script src="{src}"></script>')) is None


def test_cdn_without_pinned_version() -> None:
    src = "https://cdn.jsdelivr.net/npm/d3/dist/d3.min.js"
    assert_rejected(widget(body=f'<script src="{src}"></script>'), "allowlist")


def test_image_data_url_passes() -> None:
    assert static_scan(widget(body='<img src="data:image/png;base64,AAAA">')) is None


@pytest.mark.parametrize("target", ["innerHTML", "outerHTML"])
def test_markup_from_a_value(target: str) -> None:
    code = f'const name = location.hash; document.body.{target} = "<b>" + name;'
    assert_rejected(widget(script=code), target)


def test_markup_from_a_literal_passes() -> None:
    code = 'document.body.innerHTML = "<b>Pendulum</b>"; document.body.innerHTML = `<i>x</i>`;'
    assert static_scan(widget(script=code)) is None


def test_meta_refresh() -> None:
    assert_rejected(widget(body='<meta http-equiv="Refresh" content="0;url=x">'), "refresh")


def test_base() -> None:
    assert_rejected(widget(body='<base href="https://evil.example/">'), "<base>")


def test_form_action() -> None:
    assert_rejected(widget(body='<form action="https://evil.example/"></form>'), "action")


def test_form_without_action_passes() -> None:
    assert static_scan(widget(body='<form action=""></form>')) is None


def test_size_limit() -> None:
    assert_rejected(widget(script="//" + "x" * 60_000), "larger than")


def test_handler_with_unknown_identifier() -> None:
    body = '<button onclick="alert(1)">x</button>'
    assert_rejected(widget(body=body, script="function go() {}"), "refers to alert", line=2)


def test_handler_with_forbidden_identifier() -> None:
    body = '<button onclick="fetch(1)">x</button>'
    assert_rejected(widget(body=body), "Forbidden identifier: fetch", line=2)


def test_handler_calling_own_function_passes() -> None:
    body = '<button onclick="go(event.target.value)">x</button>'
    assert static_scan(widget(body=body, script="function go(v) {}")) is None


def test_syntax_error_has_line() -> None:
    assert_rejected(widget(script="\n\nconst = 1"), "syntax error", line=6)


def test_line_points_at_the_finding() -> None:
    script = "const a = 1;\nconst b = 2;\nfetch('/x');"
    assert_rejected(widget(script=script), "fetch", line=6)
