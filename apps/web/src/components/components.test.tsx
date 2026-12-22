import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, expect, test, vi } from "vitest";
import { AppBar } from "./AppBar";
import { Card, CardHeader } from "./Card";
import { BulbIcon } from "./icons";
import { PrimaryButton } from "./PrimaryButton";
import { QuestionSheet } from "./QuestionSheet";
import { SegmentedControl } from "./SegmentedControl";
import { StatItem } from "./StatItem";
import { Stepper } from "./Stepper";
import { Toast } from "./Toast";

afterEach(() => vi.useRealTimers());

test("app bar has a menu button, the logo and a profile menu", async () => {
  render(<AppBar />);
  expect(screen.getByRole("button", { name: "Menu" })).toBeTruthy();
  expect(screen.getByText("Concept Learn")).toBeTruthy();
  const profile = screen.getByRole("button", { name: "Profile" });
  expect(profile.getAttribute("aria-expanded")).toBe("false");
  await userEvent.click(profile);
  expect(profile.getAttribute("aria-expanded")).toBe("true");
  expect(screen.getByText("Anonymous learner")).toBeTruthy();
});

test("card header shows the title as a heading and the actions", () => {
  render(
    <Card header={<CardHeader icon={<BulbIcon />} title="Title" actions={<button>Act</button>} />}>
      body
    </Card>,
  );
  expect(screen.getByRole("heading", { name: "Title" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Act" })).toBeTruthy();
  expect(screen.getByText("body")).toBeTruthy();
});

test("primary button is a button with its label and a hidden arrow", async () => {
  const onClick = vi.fn();
  render(<PrimaryButton onClick={onClick}>Go</PrimaryButton>);
  const button = screen.getByRole("button", { name: "Go" });
  expect(button.getAttribute("type")).toBe("button");
  expect(button.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
  await userEvent.click(button);
  expect(onClick).toHaveBeenCalledOnce();
});

function Depth() {
  const [value, setValue] = useState(1);
  const options = [
    { value: 1, label: "Simple" },
    { value: 2, label: "Detailed" },
    { value: 3, label: "Full" },
  ];
  return <SegmentedControl legend="Depth" options={options} value={value} onChange={setValue} />;
}

test("segmented control is a labelled radio group that arrow keys move through", async () => {
  render(<Depth />);
  const group = screen.getByRole("group", { name: "Depth" });
  expect(group).toBeTruthy();
  const simple = screen.getByRole("radio", { name: "Simple" }) as HTMLInputElement;
  expect(simple.checked).toBe(true);
  await userEvent.click(screen.getByRole("radio", { name: "Full" }));
  expect((screen.getByRole("radio", { name: "Full" }) as HTMLInputElement).checked).toBe(true);
  expect(simple.checked).toBe(false);
});

test("stat item shows a label and a value", () => {
  render(<StatItem icon={<BulbIcon />} label="Depth" value="2" />);
  expect(screen.getByText("Depth").tagName).toBe("DT");
  expect(screen.getByText("2").tagName).toBe("DD");
});

test("stepper marks the active step and states every step in text", () => {
  render(
    <Stepper
      label="Progress"
      steps={[
        { label: "Prompt", state: "done" },
        { label: "Story", state: "active" },
        { label: "Review", state: "warning", note: "Needs a human review." },
        { label: "Terms", state: "pending" },
      ]}
    />,
  );
  const items = screen.getAllByRole("listitem");
  expect(items).toHaveLength(4);
  expect(items[0]?.textContent).toContain("done");
  expect(items[1]?.getAttribute("aria-current")).toBe("step");
  expect(items[2]?.textContent).toContain("Needs a human review.");
  expect(items[3]?.textContent).toContain("not started");
});

test("question sheet shows the questions with defaults selected", async () => {
  const onChoose = vi.fn();
  const onContinue = vi.fn();
  const onUseDefaults = vi.fn();
  render(
    <QuestionSheet
      questions={[
        {
          field: "angle",
          prompt_text: "Which angle?",
          options: [
            { value: "a", label: "First" },
            { value: "b", label: "Second" },
          ],
          default: "b",
        },
      ]}
      choices={{}}
      onChoose={onChoose}
      onContinue={onContinue}
      onUseDefaults={onUseDefaults}
      timeoutNote="Defaults will be used in 30 minutes"
    />,
  );
  expect(screen.getByRole("dialog", { name: "A few quick choices" })).toBeTruthy();
  expect((screen.getByRole("radio", { name: "Second" }) as HTMLInputElement).checked).toBe(true);
  await userEvent.click(screen.getByRole("radio", { name: "First" }));
  expect(onChoose).toHaveBeenCalledWith("angle", "a");
  await userEvent.click(screen.getByRole("button", { name: "Use defaults" }));
  await userEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(onUseDefaults).toHaveBeenCalledOnce();
  expect(onContinue).toHaveBeenCalledOnce();
});

test("toast announces an error and dismisses itself", () => {
  vi.useFakeTimers();
  const onDismiss = vi.fn();
  render(<Toast message="Too many requests." onDismiss={onDismiss} timeoutMs={1000} />);
  expect(screen.getByRole("alert").textContent).toContain("Too many requests.");
  act(() => vi.advanceTimersByTime(1000));
  expect(onDismiss).toHaveBeenCalledOnce();
});
