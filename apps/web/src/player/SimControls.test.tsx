import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PENDULUM } from "./fixture";
import { PlayerScreen } from "./PlayerScreen";

let sent: [string, unknown][];
beforeEach(() => {
  sent = [];
  vi.spyOn(window.HTMLIFrameElement.prototype, "contentWindow", "get").mockReturnValue({
    postMessage: (message: { op: string; args: unknown }) => sent.push([message.op, message.args]),
  } as unknown as Window);
});
afterEach(() => vi.restoreAllMocks());

const scrub = (t: number) =>
  fireEvent.change(screen.getByRole("slider", { name: "Position" }), {
    target: { value: String(t) },
  });

describe("simulation controls", () => {
  it("appear only while a segment with a simulation plays", () => {
    render(<PlayerScreen pkg={PENDULUM} domain="Mechanics" />);
    expect(screen.queryByRole("region", { name: "Simulation controls" })).toBeNull();
    scrub(50);
    expect(screen.getByRole("region", { name: "Simulation controls" })).toBeTruthy();
    scrub(80);
    expect(screen.queryByRole("region", { name: "Simulation controls" })).toBeNull();
  });

  it("send setParam and reset through the bridge", async () => {
    render(<PlayerScreen pkg={PENDULUM} domain="Mechanics" />);
    scrub(50);
    const slider = screen.getByRole("slider", { name: "Length (m)" });
    const shown = () => slider.closest("label")?.querySelector("output")?.textContent;
    expect(shown()).toBe("1");
    fireEvent.change(slider, { target: { value: "1.5" } });
    expect(sent).toContainEqual(["setParam", { name: "length", value: 1.5 }]);
    expect(shown()).toBe("1.5");
    await userEvent.click(screen.getByRole("button", { name: "Reset" }));
    expect(sent.at(-1)).toEqual(["reset", {}]);
    expect(shown()).toBe("1");
  });

  it("let the learner play the simulation only while the audio is paused", async () => {
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
    render(<PlayerScreen pkg={PENDULUM} domain="Mechanics" />);
    scrub(50);
    const own = (name: string) => screen.getByRole("button", { name }) as HTMLButtonElement;
    await userEvent.click(own("Play simulation"));
    expect(sent.at(-1)).toEqual(["play", {}]);
    await userEvent.click(screen.getByRole("button", { name: "Play" }));
    expect(own("Play simulation").disabled).toBe(true);
    expect(own("Pause simulation").disabled).toBe(true);
  });
});
