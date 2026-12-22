import { useEffect } from "react";
import styles from "./Toast.module.css";

/** A transient message for errors and rate limits; it closes itself after `timeoutMs`. */
export function Toast({
  message,
  onDismiss,
  tone = "error",
  timeoutMs = 8000,
}: {
  message: string;
  onDismiss: () => void;
  tone?: "error" | "info";
  timeoutMs?: number;
}) {
  useEffect(() => {
    const timer = setTimeout(onDismiss, timeoutMs);
    return () => clearTimeout(timer);
  }, [message, onDismiss, timeoutMs]);

  return (
    <div role={tone === "error" ? "alert" : "status"} className={`${styles.toast} ${styles[tone]}`}>
      <span>{message}</span>
      <button type="button" className={styles.close} aria-label="Dismiss" onClick={onDismiss}>
        ×
      </button>
    </div>
  );
}
