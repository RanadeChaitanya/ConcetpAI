import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { event, installEventSource } from "../test/fakeEventSource";
import { mockApi, runStatus } from "../test/mockApi";
import { renderWithClient } from "../test/render";
import { GeneratingScreen } from "./GeneratingScreen";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const items = () => screen.getAllByRole("listitem");
const current = () => items().find((item) => item.getAttribute("aria-current") === "step");

test("the stepper follows the SSE stream of the run", async () => {
  const sources = installEventSource();
  mockApi({ "GET /v1/runs/run-1": { body: runStatus({ phase: "created" }) } });
  renderWithClient(<GeneratingScreen runId="run-1" depth={1} />);
  expect(sources[0]?.url).toBe("/v1/runs/run-1/events");
  expect(items().map((item) => item.textContent?.split(",")[0])).toEqual([
    "Prompt",
    "Story",
    "Review",
    "Terms",
    "Simulations",
    "Audio",
    "Visuals",
    "Package",
  ]);
  act(() => sources[0]?.send(event("run.status", { phase: "simulating" })));
  expect(current()?.textContent).toContain("Simulations");
  act(() => sources[0]?.send(event("run.completed", { status: "completed" })));
  expect(screen.getByRole("status").textContent).toBe("Your story is ready.");
  expect(sources[0]?.readyState).toBe(2);
});

test("questions from the stream open the question sheet", async () => {
  const sources = installEventSource();
  mockApi({
    "GET /v1/runs/run-1": { body: runStatus() },
    "GET /v1/runs/run-1/questions": {
      body: [
        {
          field: "angle",
          prompt_text: "Which angle?",
          options: [
            { value: "a", label: "First" },
            { value: "b", label: "Second" },
          ],
          default: "a",
        },
      ],
    },
  });
  renderWithClient(<GeneratingScreen runId="run-1" depth={1} />);
  act(() => sources[0]?.send(event("architect.questions")));
  expect(await screen.findByRole("dialog", { name: "A few quick choices" })).toBeTruthy();
});

test("after repeated SSE errors it polls the run status every 3 seconds", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const sources = installEventSource();
  const calls = mockApi({ "GET /v1/runs/run-1": { body: runStatus({ phase: "aligning" }) } });
  renderWithClient(<GeneratingScreen runId="run-1" depth={1} />);
  await waitFor(() => expect(calls).toHaveLength(1));
  act(() => {
    sources[0]?.fail();
    sources[0]?.fail();
  });
  expect(sources[0]?.readyState).toBe(0);
  act(() => sources[0]?.fail());
  expect(sources[0]?.readyState).toBe(2);
  await act(() => vi.advanceTimersByTimeAsync(3000));
  await act(() => vi.advanceTimersByTimeAsync(3000));
  expect(calls.filter((call) => call.key === "GET /v1/runs/run-1").length).toBeGreaterThanOrEqual(
    3,
  );
  expect(current()?.textContent).toContain("Audio");
  expect(sources).toHaveLength(1);
});

test("a closed stream switches to polling at once", async () => {
  const sources = installEventSource();
  const calls = mockApi({ "GET /v1/runs/run-1": { body: runStatus() } });
  renderWithClient(<GeneratingScreen runId="run-1" depth={1} />);
  act(() => sources[0]?.fail(2));
  await waitFor(() => expect(calls.length).toBeGreaterThanOrEqual(1));
  expect(sources).toHaveLength(1);
});

test("without EventSource it polls", async () => {
  const calls = mockApi({ "GET /v1/runs/run-1": { body: runStatus({ phase: "visualizing" }) } });
  renderWithClient(<GeneratingScreen runId="run-1" depth={1} />);
  await waitFor(() => expect(current()?.textContent).toContain("Visuals"));
  expect(calls[0]?.key).toBe("GET /v1/runs/run-1");
});

test("Cancel asks the API to cancel the run", async () => {
  const sources = installEventSource();
  const calls = mockApi({
    "GET /v1/runs/run-1": { body: runStatus() },
    "POST /v1/runs/run-1/cancel": { status: 202, body: { cancelled: true } },
  });
  renderWithClient(<GeneratingScreen runId="run-1" depth={1} />);
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  await waitFor(() => expect(calls.map((c) => c.key)).toContain("POST /v1/runs/run-1/cancel"));
  act(() => sources[0]?.send(event("run.cancelled")));
  expect(screen.getByRole("status").textContent).toBe("Cancelled.");
  expect(screen.getByRole("button", { name: "Start a new story" })).toBeTruthy();
});

test("Listen now appears when the chosen depth is ready", async () => {
  const sources = installEventSource();
  mockApi({ "GET /v1/runs/run-1": { body: runStatus() } });
  renderWithClient(<GeneratingScreen runId="run-1" depth={2} />);
  act(() => sources[0]?.send(event("package.ready", { depth: 1, concept_id: "c-1" })));
  expect(screen.queryByRole("button", { name: "Listen now" })).toBeNull();
  act(() => sources[0]?.send(event("package.ready", { depth: 2, concept_id: "c-1" })));
  expect(screen.getByRole("button", { name: "Listen now" })).toBeTruthy();
});

test("an event that breaks its schema shows a generic error, not the body", async () => {
  vi.spyOn(console, "warn").mockImplementation(() => undefined);
  const sources = installEventSource();
  mockApi({ "GET /v1/runs/run-1": { body: runStatus() } });
  renderWithClient(<GeneratingScreen runId="run-1" depth={1} />);
  act(() => sources[0]?.send({ ...event("run.status"), type: "secret.type" }));
  const alert = screen.getByRole("alert");
  expect(alert.textContent).toBe("Something went wrong. Please try again.");
  expect(document.body.textContent).not.toContain("secret.type");
});
