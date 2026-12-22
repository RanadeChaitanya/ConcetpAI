import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ConceptPackage } from "../../../../packages/contracts/typescript/contracts";
import { PENDULUM } from "./fixture";
import { PlayerScreen } from "./PlayerScreen";

afterEach(() => vi.restoreAllMocks());

const show = (pkg: ConceptPackage = PENDULUM) => {
  render(<PlayerScreen pkg={pkg} domain="Mechanics" />);
  return document.querySelector("audio") as HTMLAudioElement;
};
const panel = () => screen.queryByRole("region", { name: "Terms" });

describe("terms panel", () => {
  it("opens from the Terms tab and when the story ends", async () => {
    const audio = show();
    expect(panel()).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Terms" }));
    expect(panel()).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Terms" }));
    expect(panel()).toBeNull();
    fireEvent.ended(audio);
    expect(panel()).toBeTruthy();
  });

  it("lists each term with its gloss, clip and a jump to where it appears", async () => {
    const audio = show();
    await userEvent.click(screen.getByRole("button", { name: "Terms" }));
    expect(
      screen.getAllByRole("listitem").map((row) => row.querySelector("strong")?.textContent),
    ).toEqual(["pendulum", "restoring force", "amplitude", "period"]);
    expect(screen.getByText(PENDULUM.terms[0]?.gloss as string)).toBeTruthy();
    expect(screen.getAllByRole("button", { name: "Clip not ready" })).toHaveLength(4);
    await userEvent.click(screen.getByRole("button", { name: "Jump to where it appears: period" }));
    expect(audio.currentTime).toBe(46.283);
  });

  it("plays a term's clip apart from the story", async () => {
    const play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
    const terms = PENDULUM.terms.map((term) => ({ ...term, audio_url: `/clips/${term.term_id}` }));
    show({ ...PENDULUM, terms });
    await userEvent.click(screen.getByRole("button", { name: "Terms" }));
    await userEvent.click(screen.getByRole("button", { name: "Play amplitude clip" }));
    expect(play).toHaveBeenCalledOnce();
    expect((play.mock.contexts[0] as HTMLAudioElement).src).toContain("/clips/amplitude");
  });

  it("says which terms are missing and why", async () => {
    const verdicts = [
      {
        item: "term:amplitude",
        status: "human_review",
        label: "amplitude",
        segment_id: "seg-003",
        reason: "The definition was not checked.",
      },
    ];
    show({
      ...PENDULUM,
      terms: PENDULUM.terms.filter((term) => term.term_id !== "amplitude"),
      provenance: { ...PENDULUM.provenance, verdicts },
    });
    await userEvent.click(screen.getByRole("button", { name: "Terms" }));
    expect(screen.getByRole("note").textContent).toContain(
      "amplitude: The definition was not checked.",
    );
  });
});
