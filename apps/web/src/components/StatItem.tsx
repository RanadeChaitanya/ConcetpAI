import type { ReactNode } from "react";
import styles from "./StatItem.module.css";

export function StatItem({
  icon,
  label,
  value,
}: {
  icon: ReactNode;
  label: string;
  value: string;
}) {
  return (
    <div className={styles.item}>
      <span className={styles.circle}>{icon}</span>
      <dl className={styles.text}>
        <dt className={styles.label}>{label}</dt>
        <dd className={styles.value}>{value}</dd>
      </dl>
    </div>
  );
}
