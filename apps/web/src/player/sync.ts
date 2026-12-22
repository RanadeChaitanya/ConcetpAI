// What the player shows at a moment of the audio (spec 15.3). A port of the pure rules in
// apps/orchestrator/player_sync.py: everything follows audio time, so seek, scrub and playback
// speed need no extra state.
import type { WordTiming } from "../../../../packages/contracts/typescript/contracts";

export type Span = { segment_id: string; start_s: number; end_s: number };

export type Cue = {
  word: number | null; // index of the highlighted word, null in a pause
  segmentId: string | null; // the segment whose visual is shown, null between segments
  simTimeS: number | null; // for sim.seek: the time since the segment started
};

/** `words` and `segments` are in time order, as the package ships them. */
export function cue(timeS: number, words: WordTiming[], segments: Span[]): Cue {
  let low = 0;
  let high = words.length; // the first word that starts after timeS
  while (low < high) {
    const middle = (low + high) >> 1;
    if ((words[middle]?.start_s ?? Infinity) <= timeS) low = middle + 1;
    else high = middle;
  }
  const index = low - 1;
  const word = timeS <= (words[index]?.end_s ?? -Infinity) ? index : null;
  const segment = segments.find((item) => item.start_s <= timeS && timeS <= item.end_s);
  return segment
    ? { word, segmentId: segment.segment_id, simTimeS: timeS - segment.start_s }
    : { word, segmentId: null, simTimeS: null };
}

/** mm:ss, for the stats row and the player bar. */
export function clock(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}
