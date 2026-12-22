import { screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mockFetch } from "../../mock/api";
import { App } from "../app/App";
import { renderWithClient } from "../test/render";
import { PENDULUM } from "./fixture";

const open = (path: string) => {
  window.history.pushState(null, "", path);
  return renderWithClient(<App />);
};

beforeEach(() => vi.stubGlobal("fetch", vi.fn(mockFetch)));
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  window.history.pushState(null, "", "/");
});

describe("concept route", () => {
  it("shows the skeleton, then the player with the fixture package", async () => {
    open("/concepts/pendulum");
    expect(screen.getByRole("region", { name: "Loading" }).getAttribute("aria-busy")).toBe("true");
    expect(await screen.findByRole("heading", { name: PENDULUM.title })).toBeTruthy();
    expect(screen.getByText("Mechanics · Depth 1, Simple")).toBeTruthy();
    expect(screen.getByRole("region", { name: "Transcript" }).textContent).toContain(
      "You are pushing a child",
    );
    expect(fetch).toHaveBeenCalledWith("/v1/concepts/pendulum/packages/1", expect.anything());
  });

  it("says an unknown concept was not found", async () => {
    open("/concepts/no-such-concept");
    expect((await screen.findByRole("alert")).textContent).toBe("This could not be found.");
    expect(screen.queryByRole("region", { name: "Player" })).toBeNull();
  });

  it("shows a generic error for an invalid package and never its body", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) =>
        String(input).endsWith("/packages/1")
          ? new Response(JSON.stringify({ ...PENDULUM, title: 42, secret_note: "BODY-TEXT" }))
          : mockFetch(input, init),
      ),
    );
    const { container } = open("/concepts/pendulum");
    // a broken contract counts as an internal failure, which the app tries once more
    expect((await screen.findByRole("alert", {}, { timeout: 4000 })).textContent).toBe(
      "Something went wrong. Please try again.",
    );
    expect(container.textContent).not.toContain("BODY-TEXT");
    expect(container.textContent).not.toContain(PENDULUM.summary);
    await waitFor(() => expect(warn).toHaveBeenCalled());
    expect(JSON.stringify(warn.mock.calls)).not.toContain("BODY-TEXT");
  });

  it("shows the still-generating state for a depth that is not ready", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) =>
        mockFetch(String(input).replace("/packages/1", "/packages/2"), init),
      ),
    );
    open("/concepts/pendulum");
    expect(await screen.findByText("Still generating this depth")).toBeTruthy();
  });
});
