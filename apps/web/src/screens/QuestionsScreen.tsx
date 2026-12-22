import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, userMessage } from "../api/client";
import type { AnswerItem, ArchitectQuestion } from "../api/contracts";
import { QuestionSheet, type Choices } from "../components/QuestionSheet";
import { Toast } from "../components/Toast";

// shortcut: equals the API default answer_timeout_min; read it from the API if it becomes per run.
export const ANSWER_TIMEOUT_MS = 30 * 60 * 1000;

export function timeoutNote(remainingMs: number): string {
  if (remainingMs <= 0) return "Defaults are being used now";
  if (remainingMs < 60_000)
    return `Defaults will be used in ${Math.ceil(remainingMs / 1000)} seconds`;
  const minutes = Math.ceil(remainingMs / 60_000);
  return `Defaults will be used in ${minutes} minute${minutes === 1 ? "" : "s"}`;
}

function answersFor(questions: ArchitectQuestion[], choices: Choices | null): AnswerItem[] {
  return questions.map((question) => {
    const chosen = choices?.[question.field];
    return chosen === undefined
      ? { field: question.field, value: question.default, source: "default" }
      : { field: question.field, value: chosen, source: "student" };
  });
}

/** Screen 2: clarifying questions. `askedAt` is when the run started waiting for answers. */
export function QuestionsScreen({
  runId,
  askedAt,
  onAnswered,
}: {
  runId: string;
  askedAt: string;
  onAnswered: () => void;
}) {
  const questions = useQuery({
    queryKey: ["questions", runId],
    queryFn: () => api.getQuestions(runId),
  });
  const [choices, setChoices] = useState<Choices>({});
  const [toast, setToast] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const submit = useMutation({
    mutationFn: (answers: AnswerItem[]) => api.submitAnswers(runId, answers),
    onSuccess: onAnswered,
    onError: (error) => setToast(userMessage(error)),
  });

  const message = toast ?? (questions.error ? userMessage(questions.error) : null);
  const list = questions.data ?? [];
  return (
    <>
      {list.length > 0 && (
        <QuestionSheet
          questions={list}
          choices={choices}
          onChoose={(field, value) => setChoices({ ...choices, [field]: value })}
          onUseDefaults={() => submit.mutate(answersFor(list, null))}
          onContinue={() => submit.mutate(answersFor(list, choices))}
          timeoutNote={timeoutNote(Date.parse(askedAt) + ANSWER_TIMEOUT_MS - now)}
          busy={submit.isPending}
        />
      )}
      {message && <Toast message={message} onDismiss={() => setToast(null)} />}
    </>
  );
}
