import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { mockApi } from "../test/mockApi";
import { renderWithClient } from "../test/render";
import { QuestionsScreen, timeoutNote } from "./QuestionsScreen";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const question = (field: string, values: string[], fallback: string) => ({
  field,
  prompt_text: `Pick ${field}`,
  options: values.map((value) => ({ value, label: `${field} ${value}` })),
  default: fallback,
});
const QUESTIONS = [
  question("starting_point", ["new", "some"], "new"),
  question("angle", ["visual", "math", "story"], "story"),
  question("example_domain", ["space", "sport"], "space"),
];

function setup() {
  const calls = mockApi({
    "GET /v1/runs/run-1/questions": { body: QUESTIONS },
    "POST /v1/runs/run-1/answers": { status: 202, body: { accepted: true } },
  });
  const onAnswered = vi.fn();
  renderWithClient(
    <QuestionsScreen runId="run-1" askedAt={new Date().toISOString()} onAnswered={onAnswered} />,
  );
  return { calls, onAnswered };
}

test("shows up to three questions on one screen with the defaults selected", async () => {
  setup();
  const dialog = await screen.findByRole("dialog", { name: "A few quick choices" });
  expect(dialog.querySelectorAll("fieldset")).toHaveLength(3);
  for (const name of ["starting_point new", "angle story", "example_domain space"]) {
    expect((screen.getByRole("radio", { name }) as HTMLInputElement).checked).toBe(true);
  }
  expect(document.activeElement).toBe(dialog);
});

test("Use defaults sends every default with source default", async () => {
  const { calls, onAnswered } = setup();
  await userEvent.click(await screen.findByRole("button", { name: "Use defaults" }));
  await waitFor(() => expect(onAnswered).toHaveBeenCalled());
  expect(calls.at(-1)?.body).toEqual({
    answers: [
      { field: "starting_point", value: "new", source: "default" },
      { field: "angle", value: "story", source: "default" },
      { field: "example_domain", value: "space", source: "default" },
    ],
  });
});

test("Continue sends the learner's choices as student answers", async () => {
  const { calls, onAnswered } = setup();
  await userEvent.click(await screen.findByRole("radio", { name: "angle math" }));
  await userEvent.click(screen.getByRole("button", { name: "Continue" }));
  await waitFor(() => expect(onAnswered).toHaveBeenCalled());
  expect(calls.at(-1)?.body).toEqual({
    answers: [
      { field: "starting_point", value: "new", source: "default" },
      { field: "angle", value: "math", source: "student" },
      { field: "example_domain", value: "space", source: "default" },
    ],
  });
});

test("the timeout note counts down from 30 minutes", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  setup();
  const timer = await screen.findByRole("timer");
  expect(timer.textContent).toBe("Defaults will be used in 30 minutes");
  act(() => vi.advanceTimersByTime(29 * 60 * 1000 + 30_000));
  expect(timer.textContent).toBe("Defaults will be used in 30 seconds");
});

test("the note wording at the edges", () => {
  expect(timeoutNote(60_000)).toBe("Defaults will be used in 1 minute");
  expect(timeoutNote(0)).toBe("Defaults are being used now");
});

test("a failed answer submission shows a toast", async () => {
  mockApi({
    "GET /v1/runs/run-1/questions": { body: QUESTIONS },
    "POST /v1/runs/run-1/answers": {
      status: 409,
      body: { error: { code: "conflict", message: "Different answers were already submitted." } },
    },
  });
  renderWithClient(
    <QuestionsScreen runId="run-1" askedAt="2026-12-22T08:00:00Z" onAnswered={vi.fn()} />,
  );
  await userEvent.click(await screen.findByRole("button", { name: "Continue" }));
  expect((await screen.findByRole("alert")).textContent).toContain("This was already done.");
});
