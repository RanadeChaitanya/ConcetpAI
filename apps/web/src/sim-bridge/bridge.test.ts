import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { SimParam } from "../../../../packages/contracts/typescript/contracts";
import { SIM_IFRAME_SANDBOX, SimBridge, simulationUrl } from "./bridge";

const CONTROLS: SimParam[] = [
  { name: "length", label: "Length", min: 0.5, max: 2, default: 1, step: 0.1 },
];

let frame: Window;
let posted: { type: string; op: string; args: Record<string, unknown>; reqId: number }[];

beforeEach(() => {
  const iframe = document.createElement("iframe");
  document.body.append(iframe);
  frame = iframe.contentWindow as Window;
  posted = [];
  vi.spyOn(frame, "postMessage").mockImplementation((message) => {
    posted.push(message as (typeof posted)[number]);
  });
});

afterEach(() => {
  document.body.replaceChildren();
  vi.useRealTimers();
});

/** A frame that answers every command the way a widget would. */
function answer(bridge: SimBridge, result: (op: string, args: Record<string, unknown>) => unknown) {
  const message = posted.at(-1);
  if (!message) throw new Error("nothing was sent");
  return bridge.receive({
    source: frame,
    data: {
      type: "sim.reply",
      reqId: message.reqId,
      ok: true,
      result: result(message.op, message.args),
    },
  });
}

test("the iframe gets scripts only", () => {
  expect(SIM_IFRAME_SANDBOX).toBe("allow-scripts");
  expect(simulationUrl("run 1:seg-001")).toBe("/v1/simulations/run%201%3Aseg-001");
});

test("commands are sent with the fixed schema", () => {
  const bridge = new SimBridge(frame, CONTROLS);
  void bridge.send("play");
  expect(posted).toEqual([{ type: "sim.cmd", op: "play", args: {}, reqId: 1 }]);
});

test.each([
  ["seek", { t: 2.5 }, { t: 2.5 }],
  ["setParam", { name: "length", value: 1.5 }, { length: 1.5 }],
  ["reset", {}, { t: 0 }],
  ["getTrace", {}, [{ t: 0, theta: 0.2 }]],
] as const)("%s is forwarded and its reply resolves", async (op, args, result) => {
  const bridge = new SimBridge(frame, CONTROLS);
  const reply = bridge.send(op, args);
  expect(posted.at(-1)).toMatchObject({ type: "sim.cmd", op, args });
  expect(answer(bridge, () => result)).toBe(true);
  await expect(reply).resolves.toEqual(result);
});

test.each([
  [{ name: "length", value: 2.5 }, "length must be between 0.5 and 2"],
  [{ name: "length", value: 0.4 }, "length must be between 0.5 and 2"],
  [{ name: "length", value: Number.NaN }, "length needs a number"],
  [{ name: "length", value: "1" }, "length needs a number"],
  [{ name: "gravity", value: 1 }, "Unknown parameter: gravity"],
])("setParam %j is refused before it is sent", async (args, message) => {
  const bridge = new SimBridge(frame, CONTROLS);
  await expect(bridge.send("setParam", args)).rejects.toThrow(message);
  expect(posted).toEqual([]);
});

test("a seek to a negative time is refused", async () => {
  await expect(new SimBridge(frame, CONTROLS).send("seek", { t: -1 })).rejects.toThrow();
  expect(posted).toEqual([]);
});

test("an unknown command is refused", async () => {
  const bridge = new SimBridge(frame, CONTROLS);
  await expect(bridge.send("eval" as "play")).rejects.toThrow("Unknown command");
  expect(posted).toEqual([]);
});

test.each([
  { type: "sim.cmd", op: "play", args: {}, reqId: 1 },
  { type: "sim.navigate", url: "https://example.com" },
  { type: "SIM.STATE", t: 1, playing: true },
  "sim.state",
  null,
])("an unknown message type is rejected: %j", (data) => {
  expect(new SimBridge(frame, CONTROLS).receive({ source: frame, data })).toBe(false);
});

test("a message from another window is rejected", () => {
  const onState = vi.fn();
  const bridge = new SimBridge(frame, CONTROLS, onState);
  const data = { type: "sim.state", t: 1, playing: true };
  expect(bridge.receive({ source: window, data })).toBe(false);
  expect(onState).not.toHaveBeenCalled();
});

test("a reply to no request is rejected", () => {
  const data = { type: "sim.reply", reqId: 7, ok: true, result: 1 };
  expect(new SimBridge(frame, CONTROLS).receive({ source: frame, data })).toBe(false);
});

test("a failed reply rejects the command", async () => {
  const bridge = new SimBridge(frame, CONTROLS);
  const reply = bridge.send("reset");
  bridge.receive({ source: frame, data: { type: "sim.reply", reqId: 1, ok: false, error: "no" } });
  await expect(reply).rejects.toThrow("no");
});

test("a command without a reply times out", async () => {
  vi.useFakeTimers();
  const reply = new SimBridge(frame, CONTROLS).send("pause");
  vi.advanceTimersByTime(5000);
  await expect(reply).rejects.toThrow("No reply to pause");
});

test("state is accepted at most every 100 ms, and only when well formed", () => {
  vi.useFakeTimers();
  const onState = vi.fn();
  const bridge = new SimBridge(frame, CONTROLS, onState);
  const state = (t: unknown) =>
    bridge.receive({ source: frame, data: { type: "sim.state", t, playing: true } });
  expect(state(0.1)).toBe(true);
  expect(state(0.2)).toBe(false);
  vi.advanceTimersByTime(100);
  expect(state("x")).toBe(false);
  expect(state(0.3)).toBe(true);
  expect(onState.mock.calls).toEqual([
    [{ type: "sim.state", t: 0.1, playing: true }],
    [{ type: "sim.state", t: 0.3, playing: true }],
  ]);
});

test("attach listens to the host window", async () => {
  const bridge = new SimBridge(frame, CONTROLS);
  const detach = bridge.attach(window);
  const reply = bridge.send("getTrace");
  const data = { type: "sim.reply", reqId: 1, ok: true, result: [] };
  window.dispatchEvent(new MessageEvent("message", { data, source: frame }));
  await expect(reply).resolves.toEqual([]);
  detach();
});
