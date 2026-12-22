import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PENDULUM } from "./fixture";
import { PlayerScreen } from "./PlayerScreen";

let play: ReturnType<typeof vi.spyOn>;
beforeEach(() => {
  play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
});
afterEach(() => vi.restoreAllMocks());

const show = () => {
  render(<PlayerScreen pkg={PENDULUM} domain="Mechanics" />);
  return document.querySelector("audio") as HTMLAudioElement;
};
const position = () => screen.getByRole("slider", { name: "Position" }) as HTMLInputElement;

describe("player bar", () => {
  it("plays and pauses", async () => {
    show();
    await userEvent.click(screen.getByRole("button", { name: "Play" }));
    expect(play).toHaveBeenCalledOnce();
    await userEvent.click(screen.getByRole("button", { name: "Pause" }));
    expect(screen.getByRole("button", { name: "Play" })).toBeTruthy();
  });

  it("skips 10 s and clamps to the audio", async () => {
    const audio = show();
    await userEvent.click(screen.getByRole("button", { name: "Forward 10 seconds" }));
    expect(audio.currentTime).toBe(10);
    expect(screen.getByText("0:10 / 1:58")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Back 10 seconds" }));
    await userEvent.click(screen.getByRole("button", { name: "Back 10 seconds" }));
    expect(audio.currentTime).toBe(0);
  });

  it("seeks the audio first when the scrubber moves", () => {
    const audio = show();
    fireEvent.change(position(), { target: { value: "50" } });
    expect(audio.currentTime).toBe(50);
    expect(position().getAttribute("aria-valuetext")).toBe("0:50 of 1:58");
  });

  it("marks where each segment starts", () => {
    show();
    const markers = document.querySelectorAll("[class*=marker]");
    expect(markers).toHaveLength(5);
    expect(parseFloat((markers[2] as HTMLElement).style.left)).toBeCloseTo((46.283 / 118) * 100, 3);
  });

  it("offers speeds from 0.75x to 1.5x", async () => {
    const audio = show();
    const speed = screen.getByRole("combobox", { name: "Speed" });
    expect(Array.from(speed.querySelectorAll("option"), (o) => o.textContent)).toEqual([
      "0.75x",
      "1x",
      "1.25x",
      "1.5x",
    ]);
    await userEvent.selectOptions(speed, "1.5");
    expect(audio.playbackRate).toBe(1.5);
  });
});

describe("keyboard", () => {
  it("uses Space, the arrows for 5 s seeks and Up and Down for volume", () => {
    const audio = show();
    const bar = screen.getByRole("region", { name: "Player" });
    fireEvent.keyDown(bar, { key: " " });
    expect(play).toHaveBeenCalledOnce();
    fireEvent.keyDown(bar, { key: "ArrowRight" });
    fireEvent.keyDown(bar, { key: "ArrowRight" });
    expect(audio.currentTime).toBe(10);
    fireEvent.keyDown(bar, { key: "ArrowLeft" });
    expect(audio.currentTime).toBe(5);
    audio.volume = 0.5;
    fireEvent.keyDown(bar, { key: "ArrowDown" });
    expect(audio.volume).toBeCloseTo(0.4);
    fireEvent.keyDown(bar, { key: "ArrowUp" });
    expect(audio.volume).toBeCloseTo(0.5);
  });

  it("leaves keys alone in the speed selector", () => {
    const audio = show();
    fireEvent.keyDown(screen.getByRole("combobox", { name: "Speed" }), { key: "ArrowRight" });
    expect(audio.currentTime).toBe(0);
  });
});
