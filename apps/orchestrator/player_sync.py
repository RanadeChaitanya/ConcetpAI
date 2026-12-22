"""What the player shows at a moment of the audio (spec 15.3). Pure logic, no UI.

Everything follows the audio time, so seeking, scrubbing and playback speed need no state.
"""

from bisect import bisect_right
from dataclasses import dataclass

from contracts.models.audio import SegmentBoundary, WordTiming


@dataclass(frozen=True)
class Cue:
    word: int | None  # index of the highlighted word, None in a pause
    segment_id: str | None  # the segment whose visual is shown, None between segments
    sim_time_s: float | None  # for sim.seek: the time since the segment started


def cue(time_s: float, words: list[WordTiming], boundaries: list[SegmentBoundary]) -> Cue:
    """`words` and `boundaries` are in time order, as the package ships them."""
    index = bisect_right([word.start_s for word in words], time_s) - 1
    word = index if index >= 0 and time_s <= words[index].end_s else None
    for bound in boundaries:
        if bound.start_s <= time_s <= bound.end_s:
            return Cue(word, bound.segment_id, time_s - bound.start_s)
    return Cue(word, None, None)
