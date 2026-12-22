"""The three golden simulations pass every stage (spec Phase 7, task 5)."""

import json
import math
from pathlib import Path
from typing import Any

import pytest
from contracts.models.simulation import SimSpec
from playwright.sync_api import Browser, Route
from sandbox.headers import SIM_HEADERS
from sandbox.verify import (
    check_invariant,
    param_problems,
    reference_problems,
    run_widget,
    static_scan,
)

SIMS = Path(__file__).parents[2] / "evals/fixtures/sims"
NAMES = ["pendulum", "projectile", "collision"]
HOST = "https://host.sandbox.invalid/"


def golden(name: str) -> SimSpec:
    content = json.loads((SIMS / f"maker.{name}.json").read_text(encoding="utf-8"))
    return SimSpec.model_validate(content["replies"][0]["response"])


@pytest.mark.parametrize("name", NAMES)
def test_golden_passes_every_stage(browser: Browser, name: str) -> None:
    spec = golden(name)
    assert static_scan(spec.html) is None
    run = run_widget(browser, spec.html)
    assert run.errors == []
    assert [check_invariant(item, run.trace).detail for item in spec.invariants] == [None] * len(
        spec.invariants
    )
    reference = spec.reference_case
    assert param_problems(reference.params, spec.controls) == []
    reference_run = run_widget(browser, spec.html, reference.params)
    assert reference_run.errors == []
    assert reference_problems(reference, reference_run.trace) == []


SEND = """async (commands) => {
  const frame = document.querySelector("iframe").contentWindow;
  const replies = [];
  for (const [reqId, [op, args]] of commands.entries()) {
    const reply = new Promise((resolve) => {
      addEventListener("message", function listen(event) {
        if (event.source === frame && event.data.reqId === reqId) {
          removeEventListener("message", listen);
          resolve(event.data);
        }
      });
    });
    frame.postMessage({ type: "sim.cmd", op, args, reqId }, "*");
    replies.push(await reply);
  }
  return replies;
}"""


def test_widget_answers_the_bridge_inside_a_sandboxed_iframe(browser: Browser) -> None:
    """The widget's half of Section 14.2, under the serving headers of Section 14.5."""
    html = golden("pendulum").html
    host = f'<iframe sandbox="allow-scripts" src="{HOST}sim" title="Pendulum"></iframe>'

    def route(route: Route) -> None:
        if route.request.url == f"{HOST}sim":
            route.fulfill(body=html, content_type="text/html", headers=SIM_HEADERS)
        else:
            route.fulfill(body=host, content_type="text/html")

    context = browser.new_context()
    try:
        context.route("**/*", route)
        page = context.new_page()
        page.goto(HOST)
        commands: list[tuple[str, dict[str, Any]]] = [
            ("setParam", {"name": "length", "value": 1.5}),
            ("seek", {"t": 1}),
            ("getTrace", {}),
            ("reset", {}),
            ("getTrace", {}),
            ("setParam", {"name": "length", "value": 9}),
        ]
        replies = page.evaluate(SEND, commands)
    finally:
        context.close()
    assert [reply["ok"] for reply in replies] == [True] * 5 + [False]
    assert len(replies[2]["result"]) == 21  # 1 s at 20 Hz, plus t = 0
    # reset goes back to t = 0 with the default length of 1 m.
    [start] = replies[4]["result"]
    assert start == {"t": 0, "theta": 0.5, "omega": 0, "energy": start["energy"]}
    assert start["energy"] == pytest.approx(9.81 * (1 - math.cos(0.5)))
    assert replies[5]["error"] == "invalid parameter length"
