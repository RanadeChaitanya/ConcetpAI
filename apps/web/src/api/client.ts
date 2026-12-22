import type { z } from "zod";
import type { AnswerItem, ApiErrorBody, ConceptRequest } from "./contracts";
import {
  acceptedSchema,
  apiErrorSchema,
  architectQuestionSchema,
  cancelledSchema,
  conceptPackageSchema,
  conceptSummarySchema,
  learnerSchema,
  runCreatedSchema,
  runStatusSchema,
} from "./schemas";

/** An API failure. `body` is a validated ApiErrorBody, or a generic `internal` one. */
export class ApiFailure extends Error {
  readonly body: ApiErrorBody;
  constructor(body: ApiErrorBody) {
    super(body.code);
    this.body = body;
  }
}

const GENERIC: ApiErrorBody = { code: "internal", message: "" };
export const REFUSAL = "This request cannot be processed. Please choose a different topic.";

/** Report a response that broke its contract: the schema name and paths, never the body. */
export function reportParseFailure(schema: string, error: z.ZodError): void {
  // shortcut: logs to the console, send it to a report endpoint once the API has one.
  console.warn("contract_mismatch", { schema, paths: error.issues.map((i) => i.path.join(".")) });
}

/** The text shown to the learner for any error (Section 16.5). Never raw bodies. */
export function userMessage(error: unknown): string {
  const body = error instanceof ApiFailure ? error.body : GENERIC;
  switch (body.code) {
    case "rate_limited": {
      const minutes = Math.max(1, Math.ceil((body.retry_after_s ?? 60) / 60));
      return `Too many requests. Try again in ${minutes} minute${minutes === 1 ? "" : "s"}.`;
    }
    case "unsafe_content":
      return REFUSAL;
    case "not_ready":
      return "Still generating";
    case "invalid_request":
      return "Please check the form and try again.";
    case "not_found":
      return "This could not be found.";
    case "conflict":
      return "This was already done.";
    default:
      return "Something went wrong. Please try again.";
  }
}

function send(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = init.body ? { "Content-Type": "application/json" } : undefined;
  return fetch(path, { credentials: "same-origin", headers, ...init });
}

async function parse<T>(name: string, schema: z.ZodType<T>, response: Response): Promise<T> {
  const data: unknown = await response.json().catch(() => undefined);
  if (!response.ok) {
    const failure = apiErrorSchema.safeParse(data);
    throw new ApiFailure(failure.success ? failure.data.error : GENERIC);
  }
  const result = schema.safeParse(data);
  if (!result.success) {
    reportParseFailure(name, result.error);
    throw new ApiFailure(GENERIC);
  }
  return result.data;
}

async function request<T>(name: string, schema: z.ZodType<T>, path: string, init?: RequestInit) {
  let response = await send(path, init);
  if (response.status === 401) {
    // First visit: the API issues an anonymous learner token as an HTTP-only cookie.
    await parse("Learner", learnerSchema, await send("/v1/learners", { method: "POST" }));
    response = await send(path, init);
  }
  return parse(name, schema, response);
}

const json = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });
const createdOrCached = runCreatedSchema.or(runStatusSchema);

export const api = {
  createRun: (body: ConceptRequest) =>
    request("RunCreated|RunStatus", createdOrCached, "/v1/runs", json(body)),
  getRun: (runId: string) =>
    request("RunStatus", runStatusSchema, `/v1/runs/${encodeURIComponent(runId)}`),
  getQuestions: (runId: string) =>
    request(
      "ArchitectQuestion[]",
      architectQuestionSchema.array(),
      `/v1/runs/${encodeURIComponent(runId)}/questions`,
    ),
  submitAnswers: (runId: string, answers: AnswerItem[]) =>
    request(
      "Accepted",
      acceptedSchema,
      `/v1/runs/${encodeURIComponent(runId)}/answers`,
      json({ answers }),
    ),
  cancelRun: (runId: string) =>
    request("Cancelled", cancelledSchema, `/v1/runs/${encodeURIComponent(runId)}/cancel`, {
      method: "POST",
    }),
  getConcept: (conceptId: string) =>
    request(
      "ConceptSummary",
      conceptSummarySchema,
      `/v1/concepts/${encodeURIComponent(conceptId)}`,
    ),
  getPackage: (conceptId: string, depth: 1 | 2 | 3) =>
    request(
      "ConceptPackage",
      conceptPackageSchema,
      `/v1/concepts/${encodeURIComponent(conceptId)}/packages/${depth}`,
    ),
  eventsUrl: (runId: string) => `/v1/runs/${encodeURIComponent(runId)}/events`,
};
