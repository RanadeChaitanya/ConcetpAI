// Hand-written Zod schemas for the API responses the app reads (Section 20.3 allows this when
// no generator exists). Each is checked against the generated type here and against its JSON
// Schema snapshot in contract.test.ts.
import { z } from "zod";
import type {
  ApiError,
  ApiErrorBody,
  ArchitectQuestion,
  ConceptPackage,
  ConceptSummary,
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

const depth = z.union([z.literal(1), z.literal(2), z.literal(3)]);

export const conceptSummarySchema = z.strictObject({
  concept_id: z.string(),
  title: z.string(),
  summary: z.string(),
  domain: z.string(),
  available_depths: z.array(depth),
  default_depth: depth,
  duration_by_depth: z.record(z.string(), z.number()),
  status: z.enum(["published", "in_review", "draft"]),
  updated_at: timestamp,
});

const wordTimingSchema = z.strictObject({
  segment_id: z.string(),
  text: z.string(),
  start_s: z.number(),
  end_s: z.number(),
});

const provenanceSchema = z.strictObject({
  role: z.enum([
    "architect",
    "storyteller",
    "term_writer",
    "reviewer",
    "comparator",
    "maker",
    "tts",
    "align",
    "image",
    "sanitizer",
  ]),
  model_id: z.string(),
  model_version: z.string(),
  temperature: z.number(),
  prompt_version: z.string(),
  input_hash: z.string(),
  output_tokens: z.int().nullable().optional(),
  latency_ms: z.int(),
});

export const visualResultSchema = z.strictObject({
  run_id: z.string(),
  segment_id: z.string(),
  kind: z.enum(["equation", "scene", "mermaid"]),
  image_uri: z.string().nullable(),
  mermaid_source: z.string().nullable(),
  mermaid_ok: z.boolean().nullable(),
  alt_text: z.string(),
  width: z.int(),
  height: z.int(),
  provenance: provenanceSchema.nullable(),
});

const simParamSchema = z.strictObject({
  name: z.string(),
  label: z.string(),
  min: z.number(),
  max: z.number(),
  default: z.number(),
  step: z.number(),
});

export const simPackageRefSchema = z.strictObject({
  sim_id: z.string(),
  status: z.enum(["passed", "human_review", "static_fallback"]),
  object_uri: z.string().nullable(),
  fallback_visual_uri: z.string().nullable(),
  controls: z.array(simParamSchema),
  playback_api: z.array(z.string()),
  static_frame_t: z.number(),
});

export const packageSegmentSchema = z.strictObject({
  segment_id: z.string(),
  title: z.string().nullable(),
  narration: z.string(),
  start_s: z.number(),
  end_s: z.number(),
  words: z.array(wordTimingSchema),
  terms_introduced: z.array(z.string()),
  equation: z.strictObject({ latex: z.string() }).nullable(),
  visual: visualResultSchema.nullable(),
  sim: simPackageRefSchema.nullable(),
  status: z.enum(["passed", "human_review"]),
  reviewer_summary: z.string().nullable(),
});

const graphLinkSchema = z.strictObject({
  concept_id: z.string(),
  title: z.string(),
  relation: z.enum(["requires", "extends", "contrasts_with"]),
});

const answerItemSchema = z.strictObject({
  field: z.enum(FIELDS),
  value: z.string(),
  source: z.enum(["student", "default", "timeout"]),
});

export const conceptPackageSchema = z.strictObject({
  concept_id: z.string(),
  version: z.string(),
  depth,
  title: z.string(),
  summary: z.string(),
  duration_s: z.number(),
  audio_url: z.string(),
  audio_mp3_url: z.string(),
  segments: z.array(packageSegmentSchema),
  intuition_map: z.strictObject({
    problem: z.string(),
    analogy: z.string(),
    building_blocks: z.array(z.string()).min(2).max(6),
    analogy_breaks: z.string(),
  }),
  terms: z.array(
    z.strictObject({
      term_id: z.string(),
      label: z.string(),
      gloss: z.string(),
      audio_url: z.string().nullable(),
      segment_id: z.string(),
    }),
  ),
  graph_links: z.strictObject({
    concept_id: z.string(),
    prerequisites: z.array(graphLinkSchema),
    follow_ups: z.array(graphLinkSchema),
  }),
  status: z.enum(["completed", "completed_with_review"]),
  provenance: z.strictObject({
    run_id: z.string(),
    prompt_version: z.string(),
    models: z.array(z.record(z.string(), z.unknown())),
    family_check: z.record(z.string(), z.string()),
    verdicts: z.array(z.record(z.string(), z.unknown())),
    answers: z.strictObject({ run_id: z.string(), answers: z.array(answerItemSchema) }),
    created_at: timestamp,
  }),
});

// Compile-time proof that each schema produces exactly the generated contract type.
export const typeChecks: [
  Same<z.infer<typeof apiErrorBodySchema>, ApiErrorBody>,
  Same<z.infer<typeof apiErrorSchema>, ApiError>,
  Same<z.infer<typeof runCreatedSchema>, RunCreated>,
  Same<z.infer<typeof runStatusSchema>, RunStatus>,
  Same<z.infer<typeof runEventSchema>, RunEvent>,
  Same<z.infer<typeof architectQuestionSchema>, ArchitectQuestion>,
  Same<z.infer<typeof conceptSummarySchema>, ConceptSummary>,
  Same<z.infer<typeof conceptPackageSchema>, ConceptPackage>,
] = [true, true, true, true, true, true, true, true];
