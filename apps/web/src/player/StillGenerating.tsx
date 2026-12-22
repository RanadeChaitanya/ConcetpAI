import styles from "./Player.module.css";

/** The player's shape while its package loads (spec 16.3). */
export function PlayerSkeleton() {
  return (
    <section className={styles.player} aria-busy="true" aria-label="Loading">
      <div className={styles.skeleton} />
      <div className={styles.skeleton} />
    </section>
  );
}

/** No package for the chosen depth yet (spec 16.3, empty states). */
export function StillGenerating({
  nearest,
  onOpenDepth,
}: {
  nearest: 1 | 2 | 3 | null;
  onOpenDepth: (depth: 1 | 2 | 3) => void;
}) {
  return (
    <section className={styles.player} aria-busy="true" aria-label="Still generating">
      <div className={styles.skeleton} />
      <p>Still generating this depth</p>
      {nearest !== null && (
        <button type="button" className={styles.link} onClick={() => onOpenDepth(nearest)}>
          Open depth {nearest} instead
        </button>
      )}
      <div className={styles.skeleton} />
    </section>
  );
}
