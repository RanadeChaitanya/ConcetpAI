import { afterEach, expect, test, vi } from "vitest";
import { mockApi, runStatus } from "../test/mockApi";
import { ApiFailure, REFUSAL, api, userMessage } from "./client";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const created = { run_id: "run-1", status: "queued", events_url: "/e", status_url: "/s" };

test("a valid response is parsed and returned", async () => {
  mockApi({ "POST /v1/runs": { status: 202, body: created } });
  expect(await api.createRun({ concept: "Gravity" })).toEqual(created);
});

test("a cached run answers with a run status", async () => {
  const cached = runStatus({ status: "completed", concept_id: "c-1" });
  mockApi({ "POST /v1/runs": { body: cached } });
  expect(await api.createRun({ concept: "Gravity" })).toEqual(cached);
});

test("a 401 issues a learner token once and retries", async () => {
  let first = true;
  const calls = mockApi({
    "GET /v1/runs/run-1": () =>
      first ? ((first = false), { status: 401 }) : { body: runStatus() },
    "POST /v1/learners": { body: { learner_id: "l-1", token: "t" } },
  });
  expect((await api.getRun("run-1")).run_id).toBe("run-1");
  expect(calls.map((c) => c.key)).toEqual([
    "GET /v1/runs/run-1",
    "POST /v1/learners",
    "GET /v1/runs/run-1",
  ]);
});

test("an API error maps to a learner message", async () => {
  mockApi({
    "POST /v1/runs": {
      status: 429,
      body: { error: { code: "rate_limited", message: "slow down", retry_after_s: 125 } },
    },
  });
  const error = await api.createRun({ concept: "Gravity" }).catch((e: unknown) => e);
  expect(error).toBeInstanceOf(ApiFailure);
  expect(userMessage(error)).toBe("Too many requests. Try again in 3 minutes.");
});

test("unsafe content shows the fixed refusal and not_ready shows Still generating", () => {
  const failure = (code: "unsafe_content" | "not_ready") => new ApiFailure({ code, message: "x" });
  expect(userMessage(failure("unsafe_content"))).toBe(REFUSAL);
  expect(userMessage(failure("not_ready"))).toBe("Still generating");
});

test("a response that breaks its schema shows a generic error and never the body", async () => {
  const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
  mockApi({ "GET /v1/runs/run-1": { body: runStatus({ status: "secret-value", extra: "leak" }) } });
  const error = await api.getRun("run-1").catch((e: unknown) => e);
  expect(userMessage(error)).toBe("Something went wrong. Please try again.");
  const report = JSON.stringify(warn.mock.calls);
  expect(report).toContain("RunStatus");
  expect(report).toContain("status");
  expect(report).not.toContain("secret-value");
  expect(report).not.toContain('leak"');
});

test("an error body that is not an ApiError is treated as generic", async () => {
  mockApi({ "GET /v1/runs/run-1": { status: 500, body: { detail: "stack trace" } } });
  const error = await api.getRun("run-1").catch((e: unknown) => e);
  expect(userMessage(error)).toBe("Something went wrong. Please try again.");
});

test("answers are posted without the run id", async () => {
  const calls = mockApi({
    "POST /v1/runs/run-1/answers": { status: 202, body: { accepted: true } },
  });
  await api.submitAnswers("run-1", [{ field: "angle", value: "a", source: "student" }]);
  expect(calls[0]?.body).toEqual({ answers: [{ field: "angle", value: "a", source: "student" }] });
});
