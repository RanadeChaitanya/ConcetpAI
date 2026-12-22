import { expect, test } from "vitest";
import type { RunEvent } from "../api/contracts";
import { INITIAL, applyEvent, applyStatus, steps, type Progress } from "./progress";

let seq = 0;
const event = (type: RunEvent["type"], payload: Record<string, unknown> = {}): RunEvent => ({
  run_id: "run-1",
  seq: ++seq,
  type,
  payload,
  created_at: "2026-12-22T08:00:00Z",
});
const fold = (events: RunEvent[]) => events.reduce(applyEvent, INITIAL);
const states = (progress: Progress) => steps(progress).map((step) => step.state);

test("phases move the active step and mark earlier steps done", () => {
  const progress = fold([event("run.status", { phase: "reviewing_terms" })]);
  expect(states(progress)).toEqual([
    "done",
    "done",
    "done",
    "active",
    "pending",
    "pending",
    "pending",
    "pending",
  ]);
});

test("a replayed event is ignored", () => {
  const first = event("run.status", { phase: "storytelling" });
  const progress = applyEvent(fold([first]), { ...first, payload: { phase: "assembling" } });
  expect(progress.reached).toBe(1);
});

test("questions put the run in awaiting_answers with the time they were asked", () => {
  const progress = fold([event("architect.questions")]);
  expect(progress.status).toBe("awaiting_answers");
  expect(progress.askedAt).toBe("2026-12-22T08:00:00Z");
  expect(steps(progress)[0]?.note).toBe("Waiting for your answers.");
  expect(fold([event("architect.questions"), event("answers.received")]).askedAt).toBeNull();
});

test("a human review segment shows a warning with a short explanation", () => {
  const progress = fold([
    event("run.status", { phase: "reviewing_story" }),
    event("story.segment_human_review", { segment_id: "s1" }),
    event("run.status", { phase: "writing_terms" }),
  ]);
  expect(steps(progress)[2]).toEqual({
    label: "Review",
    state: "warning",
    note: "Some parts wait for a human review.",
  });
});

test("a failed run marks the reached step failed", () => {
  const progress = fold([event("run.status", { phase: "synthesizing" }), event("run.failed")]);
  expect(steps(progress)[5]?.state).toBe("failed");
  expect(steps(progress)[6]?.state).toBe("pending");
});

test("a completed run marks every step done and records the ready depth", () => {
  const progress = fold([
    event("package.ready", { depth: 2, concept_id: "c-1" }),
    event("run.completed", { status: "completed_with_review" }),
  ]);
  expect(progress.status).toBe("completed_with_review");
  expect(progress.depths).toEqual([2]);
  expect(progress.conceptId).toBe("c-1");
  expect(new Set(states(progress))).toEqual(new Set(["done"]));
});

test("a polled status never moves a finished run back", () => {
  const done = fold([event("run.cancelled")]);
  const status = {
    run_id: "run-1",
    concept_id: null,
    status: "running" as const,
    phase: "storytelling",
    progress: 0.1,
    available_depths: [],
    waiting_for: null,
    error: null,
    updated_at: "2026-12-22T08:00:00Z",
  };
  expect(applyStatus(done, status).status).toBe("cancelled");
  expect(applyStatus(INITIAL, { ...status, status: "awaiting_answers" }).askedAt).toBe(
    "2026-12-22T08:00:00Z",
  );
});
