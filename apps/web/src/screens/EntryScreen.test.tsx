import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { useAppStore } from "../app/store";
import { mockApi } from "../test/mockApi";
import { renderWithClient } from "../test/render";
import { EntryScreen } from "./EntryScreen";

afterEach(() => {
  vi.unstubAllGlobals();
  useAppStore.getState().reset();
});

const created = { run_id: "run-1", status: "queued", events_url: "/e", status_url: "/s" };
const concept = () => screen.getByLabelText("Concept");
const create = () => screen.getByRole("button", { name: "Create story" });

test("a concept under 2 characters shows an inline error and sends nothing", async () => {
  const calls = mockApi({});
  renderWithClient(<EntryScreen />);
  await userEvent.type(concept(), "a");
  await userEvent.click(create());
  expect(screen.getByText("Enter 2 to 120 characters.")).toBeTruthy();
  expect(concept().getAttribute("aria-invalid")).toBe("true");
  expect(concept().getAttribute("aria-describedby")).toBe("concept-error");
  expect(calls).toHaveLength(0);
  await userEvent.type(concept(), "b");
  expect(screen.queryByText("Enter 2 to 120 characters.")).toBeNull();
});

test("a concept over 120 characters is refused", async () => {
  mockApi({});
  renderWithClient(<EntryScreen />);
  await userEvent.click(concept());
  await userEvent.paste("x".repeat(121));
  await userEvent.click(create());
  expect(screen.getByText("Enter 2 to 120 characters.")).toBeTruthy();
});

test("depth is labelled Simple, Detailed and Full", () => {
  renderWithClient(<EntryScreen />);
  const depth = screen.getByRole("group", { name: "Depth" });
  expect([...depth.querySelectorAll("label")].map((l) => l.textContent)).toEqual([
    "Simple",
    "Detailed",
    "Full",
  ]);
});

test("duration has the presets and shows the custom field only when chosen", async () => {
  mockApi({});
  renderWithClient(<EntryScreen />);
  const duration = screen.getByRole("group", { name: "Duration" });
  expect([...duration.querySelectorAll("label")].map((l) => l.textContent)).toEqual([
    "Default",
    "1 min",
    "2 min",
    "4 min",
    "8 min",
    "Custom",
  ]);
  expect(screen.queryByLabelText("Custom length in minutes")).toBeNull();
  await userEvent.click(screen.getByRole("radio", { name: "Custom" }));
  await userEvent.type(screen.getByLabelText("Custom length in minutes"), "20");
  await userEvent.type(concept(), "Gravity");
  await userEvent.click(create());
  expect(screen.getByText("Choose between 0.5 and 15 minutes.")).toBeTruthy();
});

test("the prompt counter follows the text and the field stops at 300", async () => {
  renderWithClient(<EntryScreen />);
  const prompt = screen.getByLabelText("Anything specific you want?");
  expect(prompt.getAttribute("maxlength")).toBe("300");
  await userEvent.type(prompt, "orbits");
  expect(screen.getByText("6 / 300")).toBeTruthy();
});

test("Create story sends the request and starts following the run", async () => {
  const calls = mockApi({ "POST /v1/runs": { status: 202, body: created } });
  renderWithClient(<EntryScreen />);
  await userEvent.type(concept(), "  Gravitational slingshot ");
  await userEvent.click(screen.getByRole("radio", { name: "Detailed" }));
  await userEvent.click(screen.getByRole("radio", { name: "4 min" }));
  await userEvent.click(screen.getByRole("switch", { name: "Include nearby concepts" }));
  await userEvent.type(screen.getByLabelText("Anything specific you want?"), "with a planet");
  await userEvent.click(create());
  await waitFor(() => expect(useAppStore.getState().run).toEqual({ id: "run-1", depth: 2 }));
  expect(calls[0]?.body).toEqual({
    concept: "Gravitational slingshot",
    depth: 2,
    time_s: 240,
    cover_nearby: true,
    prompt: "with a planet",
  });
});

test("an API error shows a toast with the mapped message", async () => {
  mockApi({
    "POST /v1/runs": {
      status: 422,
      body: { error: { code: "unsafe_content", message: "raw server text" } },
    },
  });
  renderWithClient(<EntryScreen />);
  await userEvent.type(concept(), "Gravity");
  await userEvent.click(create());
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Please choose a different topic.");
  expect(alert.textContent).not.toContain("raw server text");
  expect(useAppStore.getState().run).toBeNull();
});
