// Hand-written Zod schemas for the API responses the app reads (Section 20.3 allows this when
// no generator exists). Each is checked against the generated type here and against its JSON
// Schema snapshot in contract.test.ts.
import { z } from "zod";
import type {
  ApiError,
  ApiErrorBody,
  ArchitectQuestion,
  RunCreated,
  RunEvent,
  RunStatus,
} from "./contracts";

type Same<A, B> = [A] extends [B] ? ([B] extends [A] ? true : false) : false;

const FIELDS = [
  "starting_point",
  "angle",
  "example_domain",
  "math_level",
  "concept_sense",
] as const;
const timestamp = z.iso.datetime({ offset: true, local: true });

export const apiErrorBodySchema = z.strictObject({
  code: z.enum([
    "invalid_request",
    "unauthorized",
    "not_found",
    "not_ready",
    "conflict",
    "rate_limited",
    "unsafe_content",
    "run_failed",
    "internal",
  ]),
  message: z.string(),
  retry_after_s: z.int().nullable().optional(),
  field_errors: z.array(z.record(z.string(), z.unknown())).nullable().optional(),
});

export const apiErrorSchema = z.strictObject({ error: apiErrorBodySchema });

export const runCreatedSchema = z.strictObject({
  run_id: z.string(),
  status: z.literal("queued"),
  events_url: z.string(),
  status_url: z.string(),
});

export const runStatusSchema = z.strictObject({
  run_id: z.string(),
  concept_id: z.string().nullable(),
  status: z.enum([
    "queued",
    "running",
    "awaiting_answers",
    "completed",
    "completed_with_review",
    "failed",
    "cancelled",
  ]),
  phase: z.string(),
  progress: z.number(),
  available_depths: z.array(z.union([z.literal(1), z.literal(2), z.literal(3)])),
  waiting_for: z.literal("answers").nullable(),
  error: apiErrorBodySchema.nullable(),
  updated_at: timestamp,
});

export const runEventSchema = z.strictObject({
  run_id: z.string(),
  seq: z.int(),
  type: z.enum([
    "run.status",
    "architect.questions",
    "answers.received",
    "story.segment_passed",
    "story.segment_revising",
    "story.segment_human_review",
    "terms.progress",
    "sims.progress",
    "audio.progress",
    "visuals.progress",
    "package.ready",
    "run.completed",
    "run.failed",
    "run.cancelled",
  ]),
  payload: z.record(z.string(), z.unknown()),
  created_at: timestamp,
});

export const questionOptionSchema = z.strictObject({
  value: z.string(),
  label: z.string().max(60),
});

export const architectQuestionSchema = z.strictObject({
  field: z.enum(FIELDS),
  prompt_text: z.string().max(160),
  options: z.array(questionOptionSchema).min(2).max(3),
  default: z.string(),
});

// Response bodies that have no contract model (Section 10 table).
export const learnerSchema = z.strictObject({ learner_id: z.string(), token: z.string() });
export const acceptedSchema = z.strictObject({ accepted: z.literal(true) });
export const cancelledSchema = z.strictObject({ cancelled: z.literal(true) });

// Compile-time proof that each schema produces exactly the generated contract type.
export const typeChecks: [
  Same<z.infer<typeof apiErrorBodySchema>, ApiErrorBody>,
  Same<z.infer<typeof apiErrorSchema>, ApiError>,
  Same<z.infer<typeof runCreatedSchema>, RunCreated>,
  Same<z.infer<typeof runStatusSchema>, RunStatus>,
  Same<z.infer<typeof runEventSchema>, RunEvent>,
  Same<z.infer<typeof architectQuestionSchema>, ArchitectQuestion>,
] = [true, true, true, true, true, true];
