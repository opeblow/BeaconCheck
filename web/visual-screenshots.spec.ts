import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const pages = [
  ["home", "/"],
  ["review", "/review/00000000-0000-4000-8000-000000000000"],
  ["result", "/result/00000000-0000-4000-8000-000000000000"],
  ["jobs", "/jobs"],
  ["settings", "/settings"],
] as const;
const states = ["empty", "loading", "error", "full"] as const;
const viewports = [
  { name: "phone", width: 390, height: 844 },
  { name: "laptop", width: 1440, height: 1000 },
] as const;

test("capture and verify every screen state at phone and laptop widths", async ({ page, request }) => {
  test.setTimeout(300_000);
  const health = await request.get("http://127.0.0.1:8000/health");
  expect((await health.json()).development_fixture_active).toBe(true);
  for (const viewport of viewports) {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    for (const [screen, route] of pages) {
      for (const state of states) {
        await page.goto(`${route}${route.includes("?") ? "&" : "?"}state=${state}`, { waitUntil: "domcontentloaded" });
        await expect(page.getByText("Development fixture: not a real model result")).toBeVisible();
        if (state === "loading") await expect(page.getByLabel("Loading state")).toBeVisible();
        if (state === "error") await expect(page.locator(".error-box[role=alert]")).toBeVisible();
        if (state === "empty") {
          const emptyCopy: Record<string, string> = {
            home: "Create your account",
            review: "Nothing here yet",
            result: "Nothing here yet",
            jobs: "No saved jobs",
            settings: "Account not signed in",
          };
          await expect(page.getByText(emptyCopy[screen]).first()).toBeVisible();
        }
        if (state === "full") {
          if (screen === "review" && viewport.name === "phone") {
            await page.getByRole("button", { name: "Table" }).click();
            await expect(page.getByRole("heading", { name: "Bearings and distances" })).toBeVisible();
          }
          if (screen === "review") await expect(page.getByRole("heading", { name: "Bearings and distances" })).toBeVisible();
          if (screen === "result") await expect(page.getByRole("heading", { name: "Raw and adjusted linework" })).toBeVisible();
        }
        const directory = path.resolve(process.cwd(), "screenshots", viewport.name);
        fs.mkdirSync(directory, { recursive: true });
        await page.screenshot({ path: path.join(directory, `${screen}-${state}.png`), fullPage: true, caret: "initial" });
        if (screen === "review" && state === "full" && viewport.name === "phone") {
          await page.getByRole("button", { name: "Scan" }).click();
          await page.screenshot({ path: path.join(directory, "review-full-scan.png"), fullPage: true, caret: "initial" });
        }
      }
    }
  }
});

test("core text and status colors meet 4.5 to 1 contrast on paper", async ({ page }) => {
  await page.goto("/");
  const ratios = await page.evaluate(() => {
    const root = getComputedStyle(document.documentElement);
    const parse = (value: string) => {
      const color = value.trim();
      if (color.startsWith("#")) {
        const hex = color.slice(1);
        return hex.length === 3
          ? [...hex].map((digit) => parseInt(digit + digit, 16))
          : hex.match(/../g)!.map((pair) => parseInt(pair, 16));
      }
      return value.match(/\d+/g)!.slice(0, 3).map(Number);
    };
    const luminance = (rgb: number[]) => rgb.map((v) => { const x = v / 255; return x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; }).reduce((sum, channel, i) => sum + channel * [0.2126, 0.7152, 0.0722][i], 0);
    const paper = luminance(parse(root.getPropertyValue("--paper")));
    return ["--ink", "--orange", "--green", "--red"].map((token) => { const color = luminance(parse(root.getPropertyValue(token))); return (Math.max(paper, color) + .05) / (Math.min(paper, color) + .05); });
  });
  expect(ratios.every((ratio) => ratio >= 4.5)).toBeTruthy();
});
