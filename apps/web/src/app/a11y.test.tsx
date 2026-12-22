// Section 16.7 checks that can run in jsdom: keyboard reach, labels, reduced motion, contrast.
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import globalCss from "../styles/global.css?raw";
import tokensCss from "../styles/tokens.css?raw";
import { event, installEventSource } from "../test/fakeEventSource";
import { mockApi, runStatus } from "../test/mockApi";
import { renderWithClient } from "../test/render";
import { App } from "./App";
import { useAppStore } from "./store";

afterEach(() => {
  vi.unstubAllGlobals();
  useAppStore.getState().reset();
});

function unnamed(root: HTMLElement): HTMLElement[] {
  return [...root.querySelectorAll<HTMLElement>("input, textarea, button, select")].filter(
    (element) => {
      const labelled = "labels" in element && (element as HTMLInputElement).labels?.length;
      return !labelled && !element.getAttribute("aria-label") && !element.textContent?.trim();
    },
  );
}

test("screen 1 is fully usable from the keyboard and every control has a name", async () => {
  mockApi({
    "POST /v1/runs": {
      status: 202,
      body: { run_id: "run-1", status: "queued", events_url: "/e", status_url: "/s" },
    },
  });
  installEventSource();
  const { container } = renderWithClient(<App />);
  expect(unnamed(container)).toEqual([]);
  const order: string[] = [];
  for (let i = 0; i < 8; i += 1) {
    await userEvent.tab();
    const active = document.activeElement as HTMLElement;
    order.push(active.getAttribute("aria-label") ?? active.id ?? "");
  }
  expect(order.slice(0, 3)).toEqual(["Menu", "Profile", "concept"]);
  expect(order).toContain("prompt");
  screen.getByLabelText("Concept").focus();
  await userEvent.keyboard("Gravity");
  await userEvent.tab();
  await userEvent.keyboard("{ArrowRight}");
  expect((screen.getByRole("radio", { name: "Detailed" }) as HTMLInputElement).checked).toBe(true);
  screen.getByLabelText("Concept").focus();
  await userEvent.keyboard("{Enter}");
  await waitFor(() => expect(useAppStore.getState().run).toEqual({ id: "run-1", depth: 2 }));
});

test("screens 2 and 3 are reachable from the keyboard and labelled", async () => {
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
  act(() => useAppStore.getState().startRun("run-1", 1));
  const { container } = renderWithClient(<App />);
  expect(screen.getByRole("list", { name: "Progress" })).toBeTruthy();
  act(() => sources[0]?.send(event("architect.questions")));
  const dialog = await screen.findByRole("dialog", { name: "A few quick choices" });
  expect(unnamed(container)).toEqual([]);
  expect(document.activeElement).toBe(dialog);
  const reached = new Set<string>();
  for (let i = 0; i < 8; i += 1) {
    await userEvent.tab();
    reached.add(document.activeElement?.textContent || document.activeElement?.id || "");
  }
  expect(reached).toContain("Use defaults");
  expect(reached).toContain("Continue");
  expect(reached).toContain("Cancel");
});

test("reduced motion turns off animations and transitions", () => {
  const block = globalCss.slice(globalCss.indexOf("@media (prefers-reduced-motion: reduce)"));
  expect(block).toContain("animation: none !important");
  expect(block).toContain("transition: none !important");
});

function color(name: string): string {
  const match = tokensCss.match(new RegExp(`--color-${name}:\\s*(#[0-9a-fA-F]{6})`));
  if (!match?.[1]) throw new Error(`missing token ${name}`);
  return match[1];
}

function luminance(hex: string): number {
  const [r = 0, g = 0, b = 0] = [1, 3, 5].map((i) => {
    const value = parseInt(hex.slice(i, i + 2), 16) / 255;
    return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [light, dark] = [luminance(color(a)), luminance(color(b))].sort((x, y) => y - x);
  return ((light ?? 0) + 0.05) / ((dark ?? 0) + 0.05);
}

test("body text meets WCAG AA contrast on every surface it sits on", () => {
  for (const surface of ["surface", "bg", "primary-soft", "primary-offset"]) {
    expect(contrast("text", surface)).toBeGreaterThanOrEqual(4.5);
  }
});

test("the root keeps clear of the device safe areas", async () => {
  const { default: indexHtml } = await import("../../index.html?raw");
  expect(indexHtml).toContain("viewport-fit=cover");
  const root = globalCss.slice(globalCss.indexOf("#root {"));
  for (const side of ["top", "right", "bottom", "left"]) {
    expect(root).toContain(`env(safe-area-inset-${side}`);
  }
});
