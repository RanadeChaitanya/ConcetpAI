import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PENDULUM } from "./fixture";
import { PlayerScreen } from "./PlayerScreen";

afterEach(() => vi.restoreAllMocks());

const show = () => render(<PlayerScreen pkg={PENDULUM} domain="Mechanics" />);

describe("header card", () => {
  it("shows the title, domain and depth", () => {
    show();
    expect(screen.getByRole("heading", { name: "The Swing That Keeps Time" })).toBeTruthy();
    expect(screen.getByText("Mechanics · Depth 1, Simple")).toBeTruthy();
  });

  it("enables only depth 1 and says when the others come", () => {
    show();
    const depth = screen.getByRole("group", { name: "Depth" });
    const radios = Array.from(depth.querySelectorAll("input"));
    expect(radios.map((radio) => [radio.checked, radio.disabled])).toEqual([
      [true, false],
      [false, true],
      [false, true],
    ]);
    expect(screen.getByText("Depths 2 and 3 come in Phase 9.")).toBeTruthy();
  });
});

describe("about card", () => {
  it("shows the summary and plays the story", async () => {
    const play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
    show();
    expect(screen.getByText(PENDULUM.summary)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Play story" }));
    expect(play).toHaveBeenCalledOnce();
    const build = screen.getByRole("button", { name: "Build upon" });
    expect(build.getAttribute("aria-expanded")).toBe("false");
    await userEvent.click(build);
    expect(build.getAttribute("aria-expanded")).toBe("true");
  });
});

describe("stats row", () => {
  it("shows duration, depth and verified segments", () => {
    show();
    expect(screen.getByText("1:58")).toBeTruthy();
    expect(screen.getByText("1, Simple")).toBeTruthy();
    expect(screen.getByText("5 of 5 segments")).toBeTruthy();
    expect(screen.queryByText("Some parts are still being reviewed.")).toBeNull();
  });

  it("notes a package that is completed with review", () => {
    const segments = PENDULUM.segments.map((segment, index) =>
      index === 2 ? { ...segment, status: "human_review" as const } : segment,
    );
    render(
      <PlayerScreen
        pkg={{ ...PENDULUM, segments, status: "completed_with_review" }}
        domain="Mechanics"
      />,
    );
    expect(screen.getByText("4 of 5 segments")).toBeTruthy();
    expect(screen.getByText("Some parts are still being reviewed.")).toBeTruthy();
  });
});
