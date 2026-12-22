// The mock API, for the dev server and tests only (see the MOCK_API flag in vite.config.ts).
// Only tests and mock/plugin.ts import it, so a production build cannot contain it.
import { readFileSync } from "node:fs";
import { join } from "node:path";

/** Sent on every mock reply, and searched for in the production bundle to prove it is absent. */
export const MOCK_MARKER = "conceptai-mock-api";

export type MockReply = { status: number; headers: Record<string, string>; body: string | Buffer };

const ROOT = join(import.meta.dirname, "..", "..", "..");
const read = (path: string) => readFileSync(join(ROOT, path));
const fixture = (path: string) => JSON.parse(read(path).toString("utf-8"));

const PACKAGE_PATH = "apps/web/src/player/pendulum.package.json";
const sim = () => fixture("evals/fixtures/sims/maker.pendulum.json").replies[0].response;
// The same headers as apps/sandbox/headers.py (Section 14.5).
const SIM_HEADERS = {
  "Content-Security-Policy":
    "default-src 'none'; script-src 'unsafe-inline' https://cdn.jsdelivr.net " +
    "https://cdnjs.cloudflare.com; style-src 'unsafe-inline'; img-src data: blob:; " +
    "connect-src 'none'; frame-ancestors 'self'; sandbox allow-scripts",
  "X-Content-Type-Options": "nosniff",
  "Cache-Control": "public, max-age=31536000, immutable",
};

const json = (status: number, body: unknown): MockReply => ({
  status,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});
const error = (status: number, code: string, message: string) =>
  json(status, { error: { code, message } });

/** Silence as long as the story, so a real browser can play and seek (8 kHz, 8-bit, mono). */
function silence(seconds: number): Buffer {
  const samples = Math.round(seconds * 8000);
  const wav = Buffer.alloc(44 + samples, 128);
  wav.write("RIFF", 0);
  wav.writeUInt32LE(36 + samples, 4);
  wav.write("WAVEfmt ", 8);
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20); // PCM
  wav.writeUInt16LE(1, 22); // mono
  wav.writeUInt32LE(8000, 24);
  wav.writeUInt32LE(8000, 28);
  wav.writeUInt16LE(1, 32);
  wav.writeUInt16LE(8, 34);
  wav.write("data", 36);
  wav.writeUInt32LE(samples, 40);
  return wav;
}

let audio: Buffer | null = null;

/** The reply for a request, or null when the path is not one the mock serves. */
export function mockReply(method: string, url: string): MockReply | null {
  const path = decodeURIComponent(new URL(url, "http://mock").pathname);
  if (method !== "GET")
    return path.startsWith("/v1/") ? error(404, "not_found", "Not found.") : null;
  const pkg = fixture(PACKAGE_PATH);
  const concept = path.match(/^\/v1\/concepts\/([^/]+)(\/packages\/(\d))?$/);
  if (concept) {
    if (concept[1] !== "pendulum") return error(404, "not_found", "Concept not found.");
    if (!concept[2]) {
      return json(200, {
        concept_id: "pendulum",
        title: pkg.title,
        summary: pkg.summary,
        domain: "Mechanics",
        available_depths: [1],
        default_depth: 1,
        duration_by_depth: { "1": pkg.duration_s },
        status: "published",
        updated_at: pkg.provenance.created_at,
      });
    }
    if (concept[3] === "1") return json(200, pkg);
    return error(409, "not_ready", "Still generating.");
  }
  if (path.startsWith("/v1/simulations/")) {
    const widget = sim();
    if (path !== `/v1/simulations/${widget.sim_id}`) return error(404, "not_found", "Not found.");
    const headers = { "Content-Type": "text/html; charset=utf-8", ...SIM_HEADERS };
    return { status: 200, headers, body: widget.html };
  }
  if (path.startsWith("/v1/")) return error(404, "not_found", "Not found.");
  if (path === "/fixtures/pendulum/narration.mp3" || path === "/fixtures/pendulum/narration.wav") {
    audio ??= silence(pkg.duration_s);
    return { status: 200, headers: { "Content-Type": "audio/wav" }, body: audio };
  }
  const images: Record<string, string> = {
    "/fixtures/pendulum/seg-001.png": "evals/fixtures/pendulum/image.png",
    "/fixtures/pendulum/seg-004.png": "evals/fixtures/pendulum/equation.png",
  };
  const image = images[path];
  if (image) return { status: 200, headers: { "Content-Type": "image/png" }, body: read(image) };
  return null;
}

/** A fetch that answers from the mock, for tests. Unknown paths answer 404. */
export async function mockFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  const reply = mockReply(init?.method ?? "GET", String(input)) ?? error(404, "not_found", "");
  return new Response(reply.status === 204 ? null : new Uint8Array(Buffer.from(reply.body)), {
    status: reply.status,
    headers: { ...reply.headers, "X-Mock-Api": MOCK_MARKER },
  });
}
