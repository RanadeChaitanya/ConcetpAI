import type { ButtonHTMLAttributes } from "react";
import styles from "./PrimaryButton.module.css";
import { ArrowIcon } from "./icons";

type Props = ButtonHTMLAttributes<HTMLButtonElement>;

export function PrimaryButton({ children, type = "button", ...rest }: Props) {
  return (
    // The wrapper isolates stacking so the offset shadow sits behind the button.
    <span className={styles.wrap}>
      <button type={type} className={styles.primary} {...rest}>
        {children}
        <ArrowIcon />
      </button>
    </span>
  );
}

export function SecondaryButton({ type = "button", ...rest }: Props) {
  return <button type={type} className={styles.secondary} {...rest} />;
}

export function TextButton({ type = "button", ...rest }: Props) {
  return <button type={type} className={styles.text} {...rest} />;
}
