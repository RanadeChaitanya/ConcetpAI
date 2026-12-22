import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { PackageSegment } from "../../../../packages/contracts/typescript/contracts";
import { PENDULUM } from "./fixture";
import { PlayerScreen } from "./PlayerScreen";
import { VisualStage } from "./VisualStage";

afterEach(() => vi.restoreAllMocks());

const at = (id: string) => PENDULUM.segments.find((s) => s.segment_id === id) as PackageSegment;
const stage = (segment: PackageSegment | null, playing = false) =>
  render(
    <VisualStage
      segment={segment}
      simTimeS={segment ? 1.5 : null}
      playing={playing}
      seekVersion={0}
      onBridge={() => {}}
    />,
  );

describe("visual stage", () => {
  it("shows the image of the segment the audio is in, with its alt text as caption", () => {
    render(<PlayerScreen pkg={PENDULUM} domain="Mechanics" />);
    fireEvent.change(screen.getByRole("slider", { name: "Position" }), {
      target: { value: "80" },
    });
    const image = screen.getByRole("img", { name: at("seg-004").visual?.alt_text });
    expect(image.getAttribute("src")).toBe("/fixtures/pendulum/seg-004.png");
    expect(screen.getAllByText(at("seg-004").visual?.alt_text as string)).toHaveLength(1);
  });

  it("shows a checked Mermaid diagram by its source and alt text", () => {
    stage(at("seg-002"));
    expect(screen.getByRole("img", { name: at("seg-002").visual?.alt_text }).textContent).toContain(
      "flowchart LR",
    );
  });

  it("runs a simulation in an iframe with only allow-scripts", () => {
    stage(at("seg-003"));
    const frame = screen.getByTitle("Simulation for seg-003") as HTMLIFrameElement;
    expect(frame.getAttribute("sandbox")).toBe("allow-scripts");
    expect(frame.getAttribute("src")).toBe("/v1/simulations/sim-pendulum-two-swings");
  });

  it("seeks the simulation on entry and plays it only with the audio", () => {
    const sent: unknown[] = [];
    vi.spyOn(window.HTMLIFrameElement.prototype, "contentWindow", "get").mockReturnValue({
      postMessage: (message: { op: string; args: unknown }) =>
        sent.push([message.op, message.args]),
    } as unknown as Window);
    stage(at("seg-003"), true);
    expect(sent).toEqual([
      ["seek", { t: 1.5 }],
      ["play", {}],
    ]);
  });

  it("starts the simulation paused when reduced motion is set", () => {
    const sent: string[] = [];
    vi.spyOn(window.HTMLIFrameElement.prototype, "contentWindow", "get").mockReturnValue({
      postMessage: (message: { op: string }) => sent.push(message.op),
    } as unknown as Window);
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("reduce") }));
    stage(at("seg-003"), true);
    vi.unstubAllGlobals();
    expect(sent).toEqual(["seek", "pause"]);
  });

  it.each(["static_fallback", "human_review"] as const)(
    "shows the fallback with its badge for a %s simulation",
    (status) => {
      const seg = at("seg-003");
      const sim = { ...seg.sim, status, fallback_visual_uri: "/fixtures/pendulum/fallback.png" };
      const visual = { ...at("seg-001").visual, alt_text: "Two swings" };
      stage({ ...seg, sim, visual } as PackageSegment);
      expect(screen.queryByTitle("Simulation for seg-003")).toBeNull();
      expect(screen.getByRole("img", { name: "Two swings" }).getAttribute("src")).toBe(
        "/fixtures/pendulum/fallback.png",
      );
      expect(screen.getByText("Under review")).toBeTruthy();
      expect(screen.getByText("Interactive version unavailable")).toBeTruthy();
    },
  );

  it("badges a segment under review and shows nothing between segments", () => {
    stage({ ...at("seg-001"), status: "human_review" });
    expect(screen.getByText("Under review")).toBeTruthy();
    const { container } = stage(null);
    expect(container.querySelector("img, iframe")).toBeNull();
  });
});
