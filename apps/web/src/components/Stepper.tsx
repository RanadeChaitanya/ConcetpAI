import styles from "./Stepper.module.css";
import { CheckIcon, WarningIcon } from "./icons";

export type StepState = "pending" | "active" | "done" | "warning" | "failed";
export type Step = { label: string; state: StepState; note?: string };

const STATE_TEXT: Record<StepState, string> = {
  pending: "not started",
  active: "in progress",
  done: "done",
  warning: "needs attention",
  failed: "failed",
};

function Marker({ state }: { state: StepState }) {
  if (state === "done") return <CheckIcon />;
  if (state === "warning" || state === "failed") return <WarningIcon />;
  if (state === "active") return <span className={styles.spinner} />;
  return null;
}

export function Stepper({ steps, label }: { steps: Step[]; label: string }) {
  return (
    <ol className={styles.list} aria-label={label}>
      {steps.map((step) => (
        <li
          key={step.label}
          className={`${styles.step} ${styles[step.state]}`}
          aria-current={step.state === "active" ? "step" : undefined}
        >
          <span className={styles.marker}>
            <Marker state={step.state} />
          </span>
          <span>
            {step.label}
            <span className="sr-only">, {STATE_TEXT[step.state]}</span>
            {step.note && <span className={styles.note}>{step.note}</span>}
          </span>
        </li>
      ))}
    </ol>
  );
}
