import { expect, type Page, test } from "@playwright/test";

const SEG_002 = 21.446; // start of the diagram segment in the fixture package
const SEG_003 = 46.283; // start of the simulation segment

async function open(page: Page) {
  await page.goto("/concepts/pendulum");
  await expect(page.getByRole("heading", { name: "The Swing That Keeps Time" })).toBeVisible();
}

const audioTime = (page: Page) =>
  page.locator("audio").evaluate((audio: HTMLAudioElement) => audio.currentTime);

const segment = (page: Page, start: string) =>
  page
    .getByRole("region", { name: "Transcript" })
    .getByRole("button", { name: new RegExp(`^${start}`) });

async function box(page: Page, name: string) {
  const found = await page.getByRole("heading", { name }).first().boundingBox();
  if (!found) throw new Error(`${name} is not laid out`);
  return found;
}

test("desktop shows every part of the player in two columns", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await open(page);
  await page.getByRole("button", { name: "Build upon" }).click();
  await page.getByRole("button", { name: "Terms", exact: true }).click();
  for (const region of ["Player", "Transcript", "Terms", "Build upon"]) {
    await expect(page.getByRole("region", { name: region })).toBeVisible();
  }
  await expect(page.getByRole("heading", { name: "About" })).toBeVisible();
  await expect(page.getByText("Duration")).toBeVisible();
  await expect(
    page.getByRole("img", { name: "A child on a swing, seen from the side." }),
  ).toBeVisible();
  const about = await box(page, "About");
  const stats = await page.getByText("Duration").boundingBox();
  expect(stats && stats.x > about.x + 300).toBe(true); // the stats sit in the second column
  await page.screenshot({ path: "../../docs/screenshots/player_desktop.png", fullPage: true });
});

test("mobile stacks one column with the player bar stuck to the bottom", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page);
  const about = await box(page, "About");
  const title = await box(page, "The Swing That Keeps Time");
  expect(Math.abs(about.x - title.x)).toBeLessThan(2);
  const bar = page.getByRole("region", { name: "Player" });
  expect(await bar.evaluate((element) => getComputedStyle(element).position)).toBe("sticky");
  for (const y of [0, 600]) {
    await page.evaluate((top) => window.scrollTo(0, top), y);
    const barBox = await bar.boundingBox();
    const bottom = barBox ? barBox.y + barBox.height : 0;
    expect(bottom, `bar bottom at scroll ${y}`).toBeLessThanOrEqual(844);
    expect(bottom, `bar bottom at scroll ${y}`).toBeGreaterThan(844 - 4);
  }
  await page.evaluate(() => window.scrollTo(0, 0));
  const safeArea = await page.evaluate(() =>
    [...document.styleSheets]
      .flatMap((sheet) => [...sheet.cssRules])
      .some(
        (rule) =>
          rule.cssText.startsWith("#root") && rule.cssText.includes("safe-area-inset-bottom"),
      ),
  );
  expect(safeArea).toBe(true);
  await page.screenshot({ path: "../../docs/screenshots/player_mobile.png", fullPage: false });
});

test("Space plays and pauses, Right and Left seek 5 seconds", async ({ page }) => {
  await open(page);
  const bar = page.getByRole("region", { name: "Player" });
  await bar.focus();
  await page.keyboard.press("Space");
  await expect
    .poll(() => page.locator("audio").evaluate((a: HTMLAudioElement) => a.paused))
    .toBe(false);
  await page.keyboard.press("Space");
  await expect
    .poll(() => page.locator("audio").evaluate((a: HTMLAudioElement) => a.paused))
    .toBe(true);
  const start = await audioTime(page);
  await page.keyboard.press("ArrowRight");
  await expect.poll(() => audioTime(page)).toBeCloseTo(start + 5, 1);
  await page.keyboard.press("ArrowLeft");
  await expect.poll(() => audioTime(page)).toBeCloseTo(start, 1);
});

test("clicking a transcript segment seeks the audio to its start", async ({ page }) => {
  await open(page);
  await segment(page, "Now watch one swing").click();
  await expect.poll(async () => Math.abs((await audioTime(page)) - SEG_003)).toBeLessThan(0.1);
});

test("a checked diagram is drawn as SVG", async ({ page }) => {
  await open(page);
  await segment(page, "Think of a marble").click();
  await expect.poll(async () => Math.abs((await audioTime(page)) - SEG_002)).toBeLessThan(0.1);
  await expect(page.locator("[role=img] svg").first()).toBeVisible();
});

test("with reduced motion the simulation stays paused on its static frame", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await open(page);
  await segment(page, "Now watch one swing").click();
  await page.getByRole("button", { name: "Play", exact: true }).click(); // the story plays
  const sim = page.frameLocator("iframe[title^='Simulation:']");
  await expect(sim.locator("#clock")).toHaveText("t = 0.00 s");
  await page.waitForTimeout(1500);
  await expect(sim.locator("#clock")).toHaveText("t = 0.00 s");
  await expect(sim.locator("#toggle")).toHaveText("Play"); // the widget is paused
  expect(await page.locator("audio").evaluate((a: HTMLAudioElement) => a.paused)).toBe(false);
});
