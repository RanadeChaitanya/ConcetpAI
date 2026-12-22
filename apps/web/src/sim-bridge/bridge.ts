// Host side of the simulation iframe bridge (spec Section 14.2).
import type { SimParam } from "../../../../packages/contracts/typescript/contracts";

/** The only sandbox flags the simulation iframe gets (Section 14.5). */
export const SIM_IFRAME_SANDBOX = "allow-scripts";

export const simulationUrl = (simId: string) => `/v1/simulations/${encodeURIComponent(simId)}`;

export const SIM_OPS = ["play", "pause", "seek", "setParam", "reset", "getTrace"] as const;
export type SimOp = (typeof SIM_OPS)[number];

export interface SimStateMessage {
  type: "sim.state";
  t: number;
  playing: boolean;
}

const REPLY_TIMEOUT_MS = 5000;
const STATE_INTERVAL_MS = 100; // the sim sends state at most 10 times a second

type Pending = { resolve: (result: unknown) => void; reject: (error: Error) => void };

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null;

const isFiniteNumber = (value: unknown): value is number =>
  typeof value === "number" && Number.isFinite(value);

/** Why a setParam command must not be sent, or null when it may be. */
export function paramProblem(controls: SimParam[], args: Record<string, unknown>): string | null {
  const control = controls.find((item) => item.name === args.name);
  if (!control) return `Unknown parameter: ${String(args.name)}`;
  const value = args.value;
  if (!isFiniteNumber(value)) return `${control.name} needs a number`;
  if (value < control.min || value > control.max) {
    return `${control.name} must be between ${control.min} and ${control.max}`;
  }
  return null;
}

export class SimBridge {
  private nextId = 1;
  private lastState = -Infinity;
  private readonly pending = new Map<number, Pending>();

  constructor(
    private readonly target: Window,
    private readonly controls: SimParam[],
    private readonly onState: (state: SimStateMessage) => void = () => {},
  ) {}

  send(op: SimOp, args: Record<string, unknown> = {}): Promise<unknown> {
    if (!SIM_OPS.includes(op)) return Promise.reject(new Error(`Unknown command: ${op}`));
    const problem =
      op === "setParam"
        ? paramProblem(this.controls, args)
        : op === "seek" && !(isFiniteNumber(args.t) && args.t >= 0)
          ? "seek needs a time of at least 0"
          : null;
    if (problem) return Promise.reject(new Error(problem));
    const reqId = this.nextId++;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(reqId);
        reject(new Error(`No reply to ${op}`));
      }, REPLY_TIMEOUT_MS);
      this.pending.set(reqId, {
        resolve: (result) => (clearTimeout(timer), resolve(result)),
        reject: (error) => (clearTimeout(timer), reject(error)),
      });
      // The sandboxed frame's origin is "null", which cannot be named as a target origin.
      this.target.postMessage({ type: "sim.cmd", op, args, reqId }, "*");
    });
  }

  /** Handles one message, and returns whether it was accepted. */
  receive(event: Pick<MessageEvent, "source" | "data">): boolean {
    // The frame's origin is "null" for every sandboxed frame, so only its window identifies it.
    if (event.source !== this.target || !isRecord(event.data)) return false;
    const data = event.data;
    if (data.type === "sim.reply") {
      const request = typeof data.reqId === "number" && this.pending.get(data.reqId);
      if (!request || typeof data.ok !== "boolean") return false;
      this.pending.delete(data.reqId as number);
      if (data.ok) request.resolve(data.result);
      else request.reject(new Error(typeof data.error === "string" ? data.error : "Failed"));
      return true;
    }
    if (data.type === "sim.state") {
      if (!isFiniteNumber(data.t) || typeof data.playing !== "boolean") return false;
      const now = Date.now();
      if (now - this.lastState < STATE_INTERVAL_MS) return false;
      this.lastState = now;
      this.onState({ type: "sim.state", t: data.t, playing: data.playing });
      return true;
    }
    return false;
  }

  /** Listens on the host window; returns the function that stops listening. */
  attach(host: Window): () => void {
    const listener = (event: MessageEvent) => void this.receive(event);
    host.addEventListener("message", listener);
    return () => host.removeEventListener("message", listener);
  }
}
