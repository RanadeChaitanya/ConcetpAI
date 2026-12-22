// The same cases as tests/unit/test_player_sync.py, so both sides follow one rule.
import { describe, expect, it } from "vitest";
import { clock, cue } from "./sync";

const SEGMENTS = [
  { segment_id: "seg-001", start_s: 0, end_s: 1 },
  { segment_id: "seg-002", start_s: 1.25, end_s: 2 },
];
const WORDS = [
  { segment_id: "seg-001", text: "A", start_s: 0, end_s: 0.3 },
  { segment_id: "seg-001", text: "swing.", start_s: 0.3, end_s: 0.9 },
  { segment_id: "seg-002", text: "It", start_s: 1.25, end_s: 1.5 },
  { segment_id: "seg-002", text: "returns.", start_s: 1.7, end_s: 2 },
];
const at = (t: number) => cue(t, WORDS, SEGMENTS);

describe("cue", () => {
  it("finds the word and segment at a time", () => {
    expect(at(0.1)).toEqual({ word: 0, segmentId: "seg-001", simTimeS: 0.1 });
    expect(at(0.3).word).toBe(1); // a word starts where the last one ends
    expect(at(1.3).word).toBe(2);
    expect(at(1.3).simTimeS).toBeCloseTo(0.05);
  });

  it("highlights no word in a pause", () => {
    expect(at(0.95)).toEqual({ word: null, segmentId: "seg-001", simTimeS: 0.95 });
    expect(at(1.6)).toMatchObject({ word: null, segmentId: "seg-002" });
  });

  it("hides visuals between and outside segments", () => {
    for (const t of [1.1, -0.5, 2.5]) {
      expect(at(t)).toEqual({ word: null, segmentId: null, simTimeS: null });
    }
  });

  it("gives the same answer for a scrub as for playing", () => {
    const times = Array.from({ length: 240 }, (_, n) => (n - 10) / 100);
    const played = times.map(at);
    const shuffled = [...times.keys()].sort((a, b) => ((a * 7919) % 240) - ((b * 7919) % 240));
    for (const index of shuffled) expect(at(times[index] ?? 0)).toEqual(played[index]);
  });

  it("seeks the simulation to the time inside its segment", () => {
    for (const t of [1.25, 1.6, 2]) expect(at(t)).toMatchObject({ simTimeS: t - 1.25 });
  });
});

describe("clock", () => {
  it("shows minutes and seconds", () => {
    expect([clock(0), clock(59.9), clock(118), clock(-3)]).toEqual([
      "0:00",
      "0:59",
      "1:58",
      "0:00",
    ]);
  });
});
