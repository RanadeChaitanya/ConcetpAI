import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/v1": "http://api:8000" } },
  test: {
    environment: "jsdom",
    setupFiles: ["src/test-setup.ts"],
    // Lets the accessibility test read the token and base stylesheets as text.
    css: { include: [/src\/styles\/.*\.css/] },
  },
});
