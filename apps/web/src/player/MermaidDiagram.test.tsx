import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { PackageSegment } from "../../../../packages/contracts/typescript/contracts";
import { PENDULUM } from "./fixture";
import { VisualStage } from "./VisualStage";

// jsdom cannot lay out SVG text, so Mermaid itself is replaced here; the Playwright test
// e2e/player.spec.ts draws the real diagram in Chromium.
const draw = vi.hoisted(() => vi.fn());
vi.mock("mermaid", () => ({ default: { initialize: vi.fn(), render: draw } }));
afterEach(() => draw.mockReset());

const diagram = PENDULUM.segments[1] as PackageSegment;
const stage = (segment: PackageSegment) =>
  render(
    <VisualStage
      segment={segment}
      simTimeS={0}
      playing={false}
      seekVersion={0}
      onBridge={() => {}}
    />,
  );
const withVisual = (change: object): PackageSegment =>
  ({ ...diagram, visual: { ...diagram.visual, ...change } }) as PackageSegment;

describe("mermaid visuals", () => {
  it("draws a diagram the server marked valid as an SVG", async () => {
    draw.mockResolvedValue({ svg: '<svg data-testid="drawn"><g></g></svg>' });
    stage(diagram);
    expect(await screen.findByTestId("drawn")).toBeTruthy();
    expect(draw).toHaveBeenCalledWith(
      expect.stringMatching(/^mermaid-/),
      diagram.visual?.mermaid_source,
    );
    expect(
      screen.getByRole("img", { name: diagram.visual?.alt_text }).querySelector("svg"),
    ).toBeTruthy();
  });

  it("shows the source as text when the server marked it invalid, without drawing", () => {
    stage(withVisual({ mermaid_ok: false }));
    expect(screen.getByText("Diagram source (could not be drawn)")).toBeTruthy();
    expect(screen.getByRole("img").textContent).toContain("flowchart LR");
    expect(draw).not.toHaveBeenCalled();
  });

  it("falls back to the source when drawing fails, and does not throw", async () => {
    draw.mockRejectedValue(new Error("Parse error on line 2"));
    stage(diagram);
    expect(await screen.findByText("Diagram source (could not be drawn)")).toBeTruthy();
    expect(screen.getByRole("img").textContent).toContain("flowchart LR");
  });

  it("badges a diagram whose segment is under review", async () => {
    draw.mockResolvedValue({ svg: '<svg data-testid="drawn"></svg>' });
    stage({ ...diagram, status: "human_review" });
    await waitFor(() => expect(screen.getByTestId("drawn")).toBeTruthy());
    expect(screen.getByText("Under review")).toBeTruthy();
  });
});
