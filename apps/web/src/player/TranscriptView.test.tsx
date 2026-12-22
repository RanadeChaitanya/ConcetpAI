import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PENDULUM } from "./fixture";
import { PlayerScreen } from "./PlayerScreen";

afterEach(() => vi.restoreAllMocks());

const show = () => {
  render(<PlayerScreen pkg={PENDULUM} domain="Mechanics" />);
  return document.querySelector("audio") as HTMLAudioElement;
};
const scrub = (t: number) =>
  fireEvent.change(screen.getByRole("slider", { name: "Position" }), {
    target: { value: String(t) },
  });
const highlighted = () => document.querySelector("[class*=word]")?.textContent?.trim();

describe("transcript", () => {
  it("highlights the spoken word and its segment", () => {
    show();
    scrub(1.7); // "child" runs from 1.696 to 2.077
    expect(highlighted()).toBe("child");
    const segment = document.querySelector("[aria-current=true]");
    expect(segment?.textContent).toContain("You are pushing a child");
    scrub(21.3); // the pause between seg-001 and seg-002
    expect(highlighted()).toBeUndefined();
    expect(document.querySelector("[aria-current=true]")).toBeNull();
  });

  it("seeks to a segment's start when it is clicked", async () => {
    const audio = show();
    const seg3 = screen.getAllByRole("button").find((b) => b.textContent?.startsWith("Now watch"));
    await userEvent.click(seg3 as HTMLElement);
    expect(audio.currentTime).toBe(46.283);
    expect(document.querySelector("[aria-current=true]")?.textContent).toMatch(/^Now watch/);
  });

  it("keeps the active word in view unless auto-scroll is off", async () => {
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    show();
    scrub(1.7);
    expect(scroll).toHaveBeenLastCalledWith({ block: "nearest", behavior: "smooth" });
    await userEvent.click(screen.getByRole("checkbox", { name: "Auto-scroll" }));
    scroll.mockClear();
    scrub(3);
    expect(scroll).not.toHaveBeenCalled();
  });

  it("scrolls without animation when reduced motion is set", () => {
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("reduce") }));
    show();
    scrub(1.7);
    vi.unstubAllGlobals();
    expect(scroll).toHaveBeenLastCalledWith({ block: "nearest", behavior: "auto" });
  });
});
