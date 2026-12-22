import type { RunEvent, RunStatus } from "../api/contracts";
import type { Step } from "../components/Stepper";

export const STEPS = [
  "Prompt",
  "Story",
  "Review",
  "Terms",
  "Simulations",
  "Audio",
  "Visuals",
  "Package",
] as const;

// Orchestrator phases (apps/orchestrator/state.py) to stepper rows.
const PHASE_STEP: Record<string, number> = {
  created: 0,
  architect_a: 0,
  awaiting_answers: 0,
  architect_b: 0,
  storytelling: 1,
  validating_story: 1,
  revising: 1,
  reviewing_story: 2,
  writing_terms: 3,
  reviewing_terms: 3,
  simulating: 4,
  reviewing_sims: 4,
  synthesizing: 5,
  aligning: 5,
  visualizing: 6,
  assembling: 7,
  persisting: 7,
  completed: 7,
  human_review: 7,
};
const EVENT_STEP: Partial<Record<RunEvent["type"], number>> = {
  "story.segment_revising": 1,
  "story.segment_passed": 2,
  "terms.progress": 3,
  "sims.progress": 4,
  "audio.progress": 5,
  "visuals.progress": 6,
  "package.ready": 7,
  "run.completed": 7,
};
const REVIEW = 2;
const AUDIO = 5;
const FINISHED: RunStatus["status"][] = [
  "completed",
  "completed_with_review",
  "failed",
  "cancelled",
];
type Depth = 1 | 2 | 3;

export type Progress = {
  status: RunStatus["status"];
  /** The furthest stepper row the run has reached. */
  reached: number;
  warnings: Partial<Record<number, string>>;
  depths: Depth[];
  conceptId: string | null;
  /** When the run started waiting for answers, or null. */
  askedAt: string | null;
  lastSeq: number;
};

export const INITIAL: Progress = {
  status: "queued",
  reached: 0,
  warnings: {},
  depths: [],
  conceptId: null,
  askedAt: null,
  lastSeq: 0,
};

export const isFinished = (progress: Progress) => FINISHED.includes(progress.status);
const isDepth = (value: unknown): value is Depth => value === 1 || value === 2 || value === 3;
const stepOf = (phase: unknown) => (typeof phase === "string" ? (PHASE_STEP[phase] ?? 0) : 0);

/** Fold one run event into the progress. Replayed events (seq already seen) are ignored. */
export function applyEvent(progress: Progress, event: RunEvent): Progress {
  if (event.seq <= progress.lastSeq) return progress;
  const next = {
    ...progress,
    lastSeq: event.seq,
    reached: Math.max(progress.reached, EVENT_STEP[event.type] ?? 0),
  };
  const payload = event.payload;
  switch (event.type) {
    case "run.status":
      return {
        ...next,
        status: "running",
        askedAt: null,
        reached: Math.max(next.reached, stepOf(payload.phase)),
      };
    case "architect.questions":
      return { ...next, status: "awaiting_answers", askedAt: event.created_at };
    case "answers.received":
      return { ...next, status: "running", askedAt: null };
    case "story.segment_human_review": {
      // Sent by the story review, or by the audio check when a segment misses its length.
      const step = progress.reached >= AUDIO ? AUDIO : REVIEW;
      return {
        ...next,
        warnings: { ...next.warnings, [step]: "Some parts wait for a human review." },
      };
    }
    case "package.ready":
      return {
        ...next,
        depths:
          isDepth(payload.depth) && !next.depths.includes(payload.depth)
            ? [...next.depths, payload.depth]
            : next.depths,
        conceptId: typeof payload.concept_id === "string" ? payload.concept_id : next.conceptId,
      };
    case "run.completed":
      return {
        ...next,
        status: payload.status === "completed_with_review" ? "completed_with_review" : "completed",
      };
    case "run.failed":
      return { ...next, status: "failed" };
    case "run.cancelled":
      return { ...next, status: "cancelled" };
    default:
      return next;
  }
}

/** Fold a polled RunStatus into the progress. A finished run never goes back. */
export function applyStatus(progress: Progress, status: RunStatus): Progress {
  if (isFinished(progress)) return progress;
  return {
    ...progress,
    status: status.status,
    reached: Math.max(progress.reached, stepOf(status.phase)),
    depths: status.available_depths,
    conceptId: status.concept_id ?? progress.conceptId,
    askedAt: status.status === "awaiting_answers" ? (progress.askedAt ?? status.updated_at) : null,
  };
}

/** The stepper rows for the current progress. */
export function steps(progress: Progress): Step[] {
  const complete = progress.status === "completed" || progress.status === "completed_with_review";
  return STEPS.map((label, index): Step => {
    const warning = progress.warnings[index];
    if (complete || index < progress.reached) {
      return warning ? { label, state: "warning", note: warning } : { label, state: "done" };
    }
    if (index > progress.reached || progress.status === "cancelled")
      return { label, state: "pending" };
    if (progress.status === "failed") {
      return { label, state: "failed", note: "This step could not finish." };
    }
    if (warning) return { label, state: "warning", note: warning };
    if (progress.status === "awaiting_answers") {
      return { label, state: "active", note: "Waiting for your answers." };
    }
    return { label, state: "active" };
  });
}
