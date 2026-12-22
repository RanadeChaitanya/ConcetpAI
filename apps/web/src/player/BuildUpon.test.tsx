import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { PENDULUM } from "./fixture";
import { PlayerScreen } from "./PlayerScreen";

describe("build upon panel", () => {
  it("opens from the About card with prerequisites and follow-ups labelled by relation", async () => {
    const open = vi.fn();
    render(<PlayerScreen pkg={PENDULUM} domain="Mechanics" onOpenConcept={open} />);
    expect(screen.queryByRole("region", { name: "Build upon" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Build upon" }));
    const panel = screen.getByRole("region", { name: "Build upon" });
    const groups = [...panel.querySelectorAll("ul")].map((list) =>
      [...list.querySelectorAll("button")].map((chip) => chip.textContent),
    );
    expect(groups).toEqual([
      ["Gravity requires"],
      ["Mass on a spring extends", "Circular motion contrasts with"],
    ]);
    await userEvent.click(screen.getByRole("button", { name: "Circular motion contrasts with" }));
    expect(open).toHaveBeenCalledWith("fixture-rotation");
  });
});
