import { useEffect, useRef, useState } from "react";
import type { PackageSegment } from "../../../../packages/contracts/typescript/contracts";
import styles from "./Player.module.css";
import { reducedMotion } from "./VisualStage";

/** Narration per segment, with the spoken word highlighted (spec 15.3, 16.3 item 6). */
export function TranscriptView({
  segments,
  activeWord,
  activeSegment,
  onSeek,
}: {
  segments: PackageSegment[];
  activeWord: number | null; // index into all words of the package, in order
  activeSegment: string | null;
  onSeek: (timeS: number) => void;
}) {
  const [follow, setFollow] = useState(true);
  const active = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!follow || activeWord === null) return;
    // jsdom has no scrollIntoView
    active.current?.scrollIntoView?.({
      block: "nearest",
      behavior: reducedMotion() ? "auto" : "smooth",
    });
  }, [follow, activeWord]);

  let index = 0;
  return (
    <section className={styles.transcript} aria-label="Transcript">
      <label className={styles.note}>
        <input type="checkbox" checked={follow} onChange={() => setFollow(!follow)} /> Auto-scroll
      </label>
      {segments.map((segment) => {
        const current = segment.segment_id === activeSegment;
        return (
          <button
            type="button"
            key={segment.segment_id}
            className={current ? `${styles.segment} ${styles.current}` : styles.segment}
            aria-current={current || undefined}
            onClick={() => onSeek(segment.start_s)}
          >
            {segment.words.length === 0
              ? segment.narration
              : segment.words.map((word) => {
                  const mine = index++ === activeWord;
                  return (
                    <span
                      key={`${word.start_s}-${word.text}`}
                      ref={mine ? active : undefined}
                      className={mine ? styles.word : undefined}
                    >
                      {word.text}{" "}
                    </span>
                  );
                })}
          </button>
        );
      })}
    </section>
  );
}
