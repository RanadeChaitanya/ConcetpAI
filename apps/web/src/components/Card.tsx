import type { ReactNode } from "react";
import styles from "./Card.module.css";

export function CardHeader({
  icon,
  title,
  titleId,
  actions,
}: {
  icon: ReactNode;
  title: string;
  titleId?: string;
  actions?: ReactNode;
}) {
  return (
    <div className={styles.header}>
      <span className={styles.badge}>{icon}</span>
      <h2 id={titleId} className={styles.title}>
        {title}
      </h2>
      {actions && <div className={styles.actions}>{actions}</div>}
    </div>
  );
}

export function Card({ header, children }: { header?: ReactNode; children: ReactNode }) {
  return (
    <section className={styles.card}>
      {header}
      {children}
    </section>
  );
}
