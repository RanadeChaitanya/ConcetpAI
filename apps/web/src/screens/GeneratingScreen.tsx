import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, userMessage } from "../api/client";
import { useAppStore } from "../app/store";
import { Card, CardHeader } from "../components/Card";
import { BulbIcon } from "../components/icons";
import { PrimaryButton, TextButton } from "../components/PrimaryButton";
import { Stepper } from "../components/Stepper";
import { Toast } from "../components/Toast";
import styles from "./GeneratingScreen.module.css";
import { isFinished, steps, type Progress } from "./progress";
import { QuestionsScreen } from "./QuestionsScreen";
import { useRunProgress } from "./useRunProgress";

function summary(progress: Progress): string {
  switch (progress.status) {
    case "completed":
      return "Your story is ready.";
    case "completed_with_review":
      return "Your story is ready. Some parts are still under review.";
    case "failed":
      return "This story could not be created.";
    case "cancelled":
      return "Cancelled.";
    case "awaiting_answers":
      return "Waiting for your answers.";
    default:
      return "Creating your story.";
  }
}

/** Screen 3: generation progress (Section 16.3). */
export function GeneratingScreen({ runId, depth }: { runId: string; depth: 1 | 2 | 3 }) {
  const reset = useAppStore((state) => state.reset);
  const client = useQueryClient();
  const { progress, invalid } = useRunProgress(runId);
  const [answered, setAnswered] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const cancel = useMutation({
    mutationFn: () => api.cancelRun(runId),
    onSuccess: () => client.invalidateQueries({ queryKey: ["run", runId] }),
    onError: (error) => setToast(userMessage(error)),
  });
  const finished = isFinished(progress);

  return (
    <Card header={<CardHeader icon={<BulbIcon />} title="Creating your story" />}>
      <p role="status" className={styles.summary}>
        {summary(progress)}
      </p>
      <Stepper label="Progress" steps={steps(progress)} />
      <div className={styles.actions}>
        {progress.conceptId && progress.depths.includes(depth) && (
          <PrimaryButton
            // shortcut: the player route arrives with Screen 4; until then this reloads the app.
            onClick={() => window.location.assign(`/concepts/${progress.conceptId}?depth=${depth}`)}
          >
            Listen now
          </PrimaryButton>
        )}
        {finished ? (
          <TextButton onClick={reset}>Start a new story</TextButton>
        ) : (
          <TextButton onClick={() => cancel.mutate()} disabled={cancel.isPending}>
            Cancel
          </TextButton>
        )}
      </div>
      {progress.status === "awaiting_answers" && progress.askedAt && !answered && (
        <QuestionsScreen
          runId={runId}
          askedAt={progress.askedAt}
          onAnswered={() => setAnswered(true)}
        />
      )}
      {invalid && (
        <p role="alert" className={styles.error}>
          {userMessage(null)}
        </p>
      )}
      {toast && <Toast message={toast} onDismiss={() => setToast(null)} />}
    </Card>
  );
}
