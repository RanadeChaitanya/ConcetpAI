import type { ConceptGraph, GraphLink } from "../../../../packages/contracts/typescript/contracts";
import styles from "./Player.module.css";

const RELATIONS = {
  requires: "requires",
  extends: "extends",
  contrasts_with: "contrasts with",
} as const;

/** Prerequisites and follow-ups as chips (spec 16.3 item 9). */
export function BuildUpon({
  graph,
  onOpen,
}: {
  graph: ConceptGraph;
  onOpen: (conceptId: string) => void;
}) {
  const group = (title: string, links: GraphLink[]) => (
    <div>
      <h3 className={styles.groupTitle}>{title}</h3>
      {links.length === 0 ? (
        <p className={styles.note}>None yet.</p>
      ) : (
        <ul className={styles.chips}>
          {links.map((link) => (
            <li key={link.concept_id}>
              <button type="button" className={styles.chip} onClick={() => onOpen(link.concept_id)}>
                {link.title} <small className={styles.relation}>{RELATIONS[link.relation]}</small>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
  return (
    <section className={styles.terms} aria-label="Build upon">
      {group("Before this", graph.prerequisites)}
      {group("After this", graph.follow_ups)}
    </section>
  );
}
