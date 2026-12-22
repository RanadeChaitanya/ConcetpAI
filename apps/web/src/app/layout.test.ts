import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";

// CSS modules are not processed in tests, so the stylesheet is read as text.
const appCss = readFileSync(join(import.meta.dirname, "App.module.css"), "utf-8");

test("the main column widens on desktop so the player has room for two columns", () => {
  const desktop = appCss.slice(appCss.indexOf("@media (min-width: 1024px)"));
  expect(appCss).toContain("max-width: 720px");
  expect(desktop).toMatch(/\.main\s*\{\s*max-width: 1120px;/);
});
