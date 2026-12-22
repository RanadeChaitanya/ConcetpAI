import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api, userMessage } from "../api/client";
import type { ConceptRequest } from "../api/contracts";
import { useAppStore } from "../app/store";
import { Card, CardHeader } from "../components/Card";
import { BulbIcon } from "../components/icons";
import { PrimaryButton } from "../components/PrimaryButton";
import { SegmentedControl } from "../components/SegmentedControl";
import { Toast } from "../components/Toast";
import styles from "./EntryScreen.module.css";

type Depth = 1 | 2 | 3;
const DEPTHS = [
  { value: 1, label: "Simple" },
  { value: 2, label: "Detailed" },
  { value: 3, label: "Full" },
] as const;
const DURATIONS = [
  { value: "default", label: "Default" },
  { value: "60", label: "1 min" },
  { value: "120", label: "2 min" },
  { value: "240", label: "4 min" },
  { value: "480", label: "8 min" },
  { value: "custom", label: "Custom" },
] as const;
type Duration = (typeof DURATIONS)[number]["value"];
const PROMPT_MAX = 300;

type Errors = { concept?: string; minutes?: string };

/** The `time_s` to send, or an error for a custom length outside 30 to 900 seconds. */
function timeSeconds(duration: Duration, minutes: string): number | null | Error {
  if (duration === "default") return null;
  if (duration !== "custom") return Number(duration);
  const seconds = Math.round(Number(minutes) * 60);
  return minutes.trim() && seconds >= 30 && seconds <= 900
    ? seconds
    : new Error("Choose between 0.5 and 15 minutes.");
}

/** Screen 1: concept entry (Section 16.3). */
export function EntryScreen() {
  const startRun = useAppStore((state) => state.startRun);
  const [concept, setConcept] = useState("");
  const [depth, setDepth] = useState<Depth>(1);
  const [duration, setDuration] = useState<Duration>("default");
  const [minutes, setMinutes] = useState("");
  const [nearby, setNearby] = useState(false);
  const [prompt, setPrompt] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [toast, setToast] = useState<string | null>(null);

  const create = useMutation({
    mutationFn: (body: ConceptRequest) => api.createRun(body),
    onSuccess: (run) => startRun(run.run_id, depth),
    onError: (error) => setToast(userMessage(error)),
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    const name = concept.trim();
    const time = timeSeconds(duration, minutes);
    const found: Errors = {};
    if (name.length < 2 || name.length > 120) found.concept = "Enter 2 to 120 characters.";
    if (time instanceof Error) found.minutes = time.message;
    setErrors(found);
    if (found.concept || time instanceof Error) return;
    create.mutate({
      concept: name,
      depth,
      time_s: time,
      cover_nearby: nearby,
      prompt: prompt.trim() || null,
    });
  }

  return (
    <Card
      header={
        <CardHeader
          icon={<BulbIcon />}
          title="What do you want to understand?"
          titleId="entry-title"
        />
      }
    >
      <form className={styles.form} onSubmit={submit} noValidate aria-labelledby="entry-title">
        <div className={styles.field}>
          <label htmlFor="concept">Concept</label>
          <input
            id="concept"
            className={styles.input}
            value={concept}
            required
            aria-invalid={errors.concept ? true : undefined}
            aria-describedby={errors.concept ? "concept-error" : undefined}
            onChange={(event) => {
              setConcept(event.target.value);
              setErrors({ ...errors, concept: undefined });
            }}
          />
          {errors.concept && (
            <p id="concept-error" className={styles.error}>
              {errors.concept}
            </p>
          )}
        </div>

        <SegmentedControl legend="Depth" options={DEPTHS} value={depth} onChange={setDepth} />

        <div className={styles.field}>
          <SegmentedControl
            legend="Duration"
            options={DURATIONS}
            value={duration}
            onChange={setDuration}
          />
          {duration === "custom" && (
            <>
              <label htmlFor="minutes">Custom length in minutes</label>
              <input
                id="minutes"
                className={styles.input}
                type="number"
                inputMode="decimal"
                min="0.5"
                max="15"
                step="0.5"
                value={minutes}
                aria-invalid={errors.minutes ? true : undefined}
                aria-describedby={errors.minutes ? "minutes-error" : undefined}
                onChange={(event) => {
                  setMinutes(event.target.value);
                  setErrors({ ...errors, minutes: undefined });
                }}
              />
              {errors.minutes && (
                <p id="minutes-error" className={styles.error}>
                  {errors.minutes}
                </p>
              )}
            </>
          )}
        </div>

        <label className={styles.toggle}>
          <input
            type="checkbox"
            role="switch"
            checked={nearby}
            onChange={(event) => setNearby(event.target.checked)}
          />
          Include nearby concepts
        </label>

        <div className={styles.field}>
          <label htmlFor="prompt">Anything specific you want?</label>
          <textarea
            id="prompt"
            className={styles.input}
            rows={3}
            maxLength={PROMPT_MAX}
            value={prompt}
            aria-describedby="prompt-count"
            onChange={(event) => setPrompt(event.target.value)}
          />
          <p id="prompt-count" className={styles.counter}>
            {prompt.length} / {PROMPT_MAX}
          </p>
        </div>

        <div>
          <PrimaryButton type="submit" disabled={create.isPending}>
            Create story
          </PrimaryButton>
        </div>
      </form>
      {toast && <Toast message={toast} onDismiss={() => setToast(null)} />}
    </Card>
  );
}
