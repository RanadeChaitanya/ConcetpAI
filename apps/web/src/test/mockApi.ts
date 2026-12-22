import { vi } from "vitest";

type Reply = { status?: number; body?: unknown };
type Route = Reply | ((init: RequestInit | undefined) => Reply);

/** Replace fetch with a router keyed by "METHOD /path". Unknown routes answer 404. */
export function mockApi(routes: Record<string, Route>) {
  const calls: { key: string; body: unknown }[] = [];
  const fetchMock = vi.fn(async (path: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${path}`;
    calls.push({ key, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const route = routes[key];
    const reply = typeof route === "function" ? route(init) : (route ?? { status: 404 });
    return new Response(reply.body === undefined ? "" : JSON.stringify(reply.body), {
      status: reply.status ?? 200,
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}

export const runStatus = (overrides: Record<string, unknown> = {}) => ({
  run_id: "run-1",
  concept_id: null,
  status: "running",
  phase: "storytelling",
  progress: 0.1,
  available_depths: [],
  waiting_for: null,
  error: null,
  updated_at: "2026-12-22T08:00:00.000000Z",
  ...overrides,
});
