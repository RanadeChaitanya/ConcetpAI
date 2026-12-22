import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";
import { mockApi } from "./mock/plugin";

// MOCK_API=1 is a build-time flag for the dev server: it answers /v1 and /fixtures from
// mock/api.ts instead of proxying to the API, so the player can be opened without Docker.
// The plugin applies to `vite` only, never to `vite build`, so production bundles hold no mock.
const MOCK = process.env.MOCK_API === "1";

export default defineConfig({
  plugins: [react(), ...(MOCK ? [mockApi()] : [])],
  server: MOCK ? {} : { proxy: { "/v1": "http://api:8000" } },
  test: {
    environment: "jsdom",
    setupFiles: ["src/test-setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    // Lets the accessibility test read the token and base stylesheets as text.
    css: { include: [/src\/styles\/.*\.css/] },
  },
});
