// Browser tests for the player (spec 18.5), against the Vite dev server with the mock API.
// One worker: the machine has 16 GB and runs other work.
import { defineConfig, devices } from "@playwright/test";

const PORT = 5199;

export default defineConfig({
  testDir: "e2e",
  workers: 1,
  fullyParallel: false,
  retries: 0,
  reporter: [["list"]],
  use: { baseURL: `http://localhost:${PORT}`, trace: "off" },
  webServer: {
    command: `pnpm exec vite --port ${PORT} --strictPort`,
    env: { MOCK_API: "1" },
    url: `http://localhost:${PORT}/concepts/pendulum`,
    reuseExistingServer: false,
    timeout: 120_000,
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
