import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PENDULUM } from "./fixture";
import { PlayerScreen } from "./PlayerScreen";
import { StillGenerating } from "./StillGenerating";

afterEach(() => vi.restoreAllMocks());

describe("empty and error states", () => {
  it("shows a skeleton while a depth is still generating, with the nearest depth", async () => {
    const open = vi.fn();
    render(<StillGenerating nearest={1} onOpenDepth={open} />);
    expect(screen.getByRole("region", { name: "Still generating" }).getAttribute("aria-busy")).toBe(
      "true",
    );
    expect(screen.getByText("Still generating this depth")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Open depth 1 instead" }));
    expect(open).toHaveBeenCalledWith(1);
  });

  it("offers no depth link when none is ready", () => {
    render(<StillGenerating nearest={null} onOpenDepth={() => {}} />);
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("keeps the transcript readable and offers a retry when the audio fails", async () => {
    const load = vi.spyOn(HTMLMediaElement.prototype, "load").mockImplementation(() => {});
    render(<PlayerScreen pkg={PENDULUM} domain="Mechanics" />);
    fireEvent.error(document.querySelector("audio") as HTMLAudioElement);
    expect(screen.getByRole("alert").textContent).toContain("The audio could not be loaded.");
    expect(screen.getByRole("region", { name: "Transcript" }).textContent).toContain(
      "You are pushing a child",
    );
    await userEvent.click(screen.getByRole("button", { name: "Retry audio" }));
    expect(load).toHaveBeenCalledOnce();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("reports a refused play as an audio failure", async () => {
    vi.spyOn(HTMLMediaElement.prototype, "play").mockRejectedValue(new Error("NotSupported"));
    render(<PlayerScreen pkg={PENDULUM} domain="Mechanics" />);
    await userEvent.click(screen.getByRole("button", { name: "Play story" }));
    expect(await screen.findByRole("alert")).toBeTruthy();
  });

  it("names every control and reaches it from the keyboard", async () => {
    const { container } = render(<PlayerScreen pkg={PENDULUM} domain="Mechanics" />);
    const controls = [...container.querySelectorAll<HTMLElement>("button, input, select")];
    const unnamed = controls.filter(
      (element) =>
        !element.getAttribute("aria-label") &&
        !element.textContent?.trim() &&
        !(element as HTMLInputElement).labels?.length,
    );
    expect(unnamed).toEqual([]);
    const reached = new Set<Element>();
    for (let i = 0; i < controls.length + 2; i += 1) {
      await userEvent.tab();
      if (document.activeElement) reached.add(document.activeElement);
    }
    const enabled = controls.filter((element) => !(element as HTMLButtonElement).disabled);
    // Radios in one group take one tab stop, as native radio groups do.
    const missed = enabled.filter(
      (element) => !reached.has(element) && element.getAttribute("type") !== "radio",
    );
    expect(missed).toEqual([]);
  });
});
