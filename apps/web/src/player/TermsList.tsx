import type { ConceptPackage } from "../../../../packages/contracts/typescript/contracts";
import styles from "./Player.module.css";

type Missing = { label: string; reason: string };

/** Terms whose definition failed review, as the package records them in its verdicts. */
export function missingTerms(pkg: ConceptPackage): Missing[] {
  return pkg.provenance.verdicts
    .filter((verdict) => String(verdict.item).startsWith("term:"))
    .map((verdict) => ({ label: String(verdict.label), reason: String(verdict.reason) }));
}

/** Terms panel rows (spec 15.4, 16.3 item 8). Clips play here only, never in the story. */
export function TermsList({ pkg, onJump }: { pkg: ConceptPackage; onJump: (t: number) => void }) {
  const missing = missingTerms(pkg);
  const start = (segmentId: string) =>
    pkg.segments.find((segment) => segment.segment_id === segmentId)?.start_s ?? 0;
  return (
    <section className={styles.terms} aria-label="Terms">
      <ul className={styles.rows}>
        {pkg.terms.map((term) => (
          <li key={term.term_id} className={styles.row}>
            <strong>{term.label}</strong>
            <p>{term.gloss}</p>
            <div className={styles.actions}>
              <button
                type="button"
                disabled={term.audio_url === null}
                // shortcut: a second clip does not stop the first, fine while clips are 35 s at most
                onClick={() => term.audio_url && void new Audio(term.audio_url).play()}
              >
                {term.audio_url === null ? "Clip not ready" : `Play ${term.label} clip`}
              </button>
              <button type="button" onClick={() => onJump(start(term.segment_id))}>
                Jump to where it appears<span className={styles.hidden}>: {term.label}</span>
              </button>
            </div>
          </li>
        ))}
      </ul>
      {missing.length > 0 && (
        <div className={styles.notice} role="note">
          <p>Some terms are not explained yet because their definitions are still under review:</p>
          <ul>
            {missing.map((term) => (
              <li key={term.label}>
                {term.label}: {term.reason}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
