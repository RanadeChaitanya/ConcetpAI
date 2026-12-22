import { useEffect, useRef } from "react";
import type { ArchitectQuestion } from "../api/contracts";
import styles from "./QuestionSheet.module.css";
import { PrimaryButton, SecondaryButton } from "./PrimaryButton";
import { SegmentedControl } from "./SegmentedControl";

export type Choices = Partial<Record<ArchitectQuestion["field"], string>>;

/** Clarifying questions: a sheet on mobile, a dialog on desktop (Section 16.3, Screen 2). */
export function QuestionSheet({
  questions,
  choices,
  onChoose,
  onUseDefaults,
  onContinue,
  timeoutNote,
  busy = false,
}: {
  questions: ArchitectQuestion[];
  choices: Choices;
  onChoose: (field: ArchitectQuestion["field"], value: string) => void;
  onUseDefaults: () => void;
  onContinue: () => void;
  timeoutNote: string;
  busy?: boolean;
}) {
  const dialog = useRef<HTMLDivElement>(null);
  // Move focus into the sheet when it opens, so keyboard users start on the questions.
  useEffect(() => dialog.current?.focus(), []);
  return (
    <div className={styles.backdrop}>
      <div
        ref={dialog}
        role="dialog"
        aria-labelledby="questions-title"
        tabIndex={-1}
        className={styles.sheet}
      >
        <h2 id="questions-title" className={styles.title}>
          A few quick choices
        </h2>
        <div className={styles.questions}>
          {questions.slice(0, 3).map((question) => (
            <SegmentedControl
              key={question.field}
              legend={question.prompt_text}
              options={question.options}
              value={choices[question.field] ?? question.default}
              onChange={(value) => onChoose(question.field, value)}
            />
          ))}
        </div>
        <p className={styles.note} role="timer" aria-live="off">
          {timeoutNote}
        </p>
        <div className={styles.actions}>
          <SecondaryButton onClick={onUseDefaults} disabled={busy}>
            Use defaults
          </SecondaryButton>
          <PrimaryButton onClick={onContinue} disabled={busy}>
            Continue
          </PrimaryButton>
        </div>
      </div>
    </div>
  );
}
