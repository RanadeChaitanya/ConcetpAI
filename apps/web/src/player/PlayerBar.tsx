import type { KeyboardEvent } from "react";
import { useState } from "react";
import type { PackageSegment } from "../../../../packages/contracts/typescript/contracts";
import { PauseIcon, PlayIcon } from "../components/icons";
import styles from "./Player.module.css";
import { clock } from "./sync";
import { type Player, SPEEDS } from "./usePlayer";

const TYPING = new Set(["INPUT", "SELECT", "TEXTAREA"]);

/** Space plays and pauses, Left and Right seek 5 s, Up and Down change the volume (spec 16.7). */
export function playerKeys(player: Player, event: KeyboardEvent<HTMLElement>) {
  const target = event.target as HTMLElement;
  if (TYPING.has(target.tagName)) return;
  if (event.key === " " && target.tagName === "BUTTON") return; // the button handles Space itself
  const actions: Record<string, () => void> = {
    " ": player.toggle,
    ArrowLeft: () => player.skip(-5),
    ArrowRight: () => player.skip(5),
    ArrowUp: () => player.changeVolume(0.1),
    ArrowDown: () => player.changeVolume(-0.1),
  };
  const action = actions[event.key];
  if (!action) return;
  event.preventDefault();
  action();
}

export function PlayerBar({
  player,
  durationS,
  segments,
}: {
  player: Player;
  durationS: number;
  segments: PackageSegment[];
}) {
  const [rate, setRate] = useState(1);
  return (
    <section
      className={styles.bar}
      aria-label="Player"
      tabIndex={0}
      onKeyDown={(event) => playerKeys(player, event)}
    >
      <button type="button" className={styles.round} onClick={player.toggle}>
        {player.playing ? <PauseIcon /> : <PlayIcon />}
        <span className={styles.hidden}>{player.playing ? "Pause" : "Play"}</span>
      </button>
      <button type="button" aria-label="Back 10 seconds" onClick={() => player.skip(-10)}>
        −10 s
      </button>
      <button type="button" aria-label="Forward 10 seconds" onClick={() => player.skip(10)}>
        +10 s
      </button>
      <div className={styles.scrub}>
        <input
          type="range"
          aria-label="Position"
          aria-valuetext={`${clock(player.time)} of ${clock(durationS)}`}
          min={0}
          max={durationS}
          step={0.1}
          value={player.time}
          onChange={(event) => player.seek(Number(event.target.value))}
        />
        {segments.map((segment) => (
          <span
            key={segment.segment_id}
            className={styles.marker}
            style={{ left: `${(segment.start_s / durationS) * 100}%` }}
            aria-hidden="true"
          />
        ))}
      </div>
      <span className={styles.time}>
        {clock(player.time)} / {clock(durationS)}
      </span>
      <label className={styles.speed}>
        Speed
        <select
          value={rate}
          onChange={(event) => {
            setRate(Number(event.target.value));
            player.setRate(Number(event.target.value));
          }}
        >
          {SPEEDS.map((speed) => (
            <option key={speed} value={speed}>
              {speed}x
            </option>
          ))}
        </select>
      </label>
    </section>
  );
}
