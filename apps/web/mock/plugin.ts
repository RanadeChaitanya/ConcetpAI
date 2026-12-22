// Vite dev-server middleware that answers from mock/api.ts. It is registered only for `vite`
// (apply: "serve") and only when MOCK_API=1, so `vite build` never loads it.
import type { Plugin } from "vite";
import { MOCK_MARKER, mockReply } from "./api";

/** Answers a byte range, which browsers need to seek in audio. */
function range(header: string | undefined, size: number): [number, number] | null {
  const match = header?.match(/^bytes=(\d*)-(\d*)$/);
  if (!match) return null;
  const start = match[1] ? Number(match[1]) : Math.max(0, size - Number(match[2]));
  const end = match[1] && match[2] ? Math.min(Number(match[2]), size - 1) : size - 1;
  return start <= end ? [start, end] : null;
}

export function mockApi(): Plugin {
  return {
    name: "conceptai-mock-api",
    apply: "serve",
    configureServer(server) {
      server.middlewares.use((request, response, next) => {
        const reply = mockReply(request.method ?? "GET", request.url ?? "/");
        if (!reply) return next();
        const body = Buffer.from(reply.body);
        const part = reply.headers["Content-Type"]?.startsWith("audio/")
          ? range(request.headers.range, body.length)
          : null;
        response.setHeader("X-Mock-Api", MOCK_MARKER);
        response.setHeader("Accept-Ranges", "bytes");
        for (const [name, value] of Object.entries(reply.headers)) response.setHeader(name, value);
        if (part) {
          response.statusCode = 206;
          response.setHeader("Content-Range", `bytes ${part[0]}-${part[1]}/${body.length}`);
          response.end(body.subarray(part[0], part[1] + 1));
          return;
        }
        response.statusCode = reply.status;
        response.end(body);
      });
    },
  };
}
