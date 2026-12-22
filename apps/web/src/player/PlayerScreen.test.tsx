import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PENDULUM } from "./fixture";
import { PlayerScreen } from "./PlayerScreen";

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
