import { expect, test } from "@playwright/test";
import path from "node:path";
import { spawnSync } from "node:child_process";

test("local fixture mode remains labelled through upload, review, compute and report", async ({ page }) => {
  const email = `field-${Date.now()}@example.com`;
  await page.goto("/");
  await expect(page.getByText("Development fixture: not a real model result")).toBeVisible();
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill("playwright-password-2026");
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await expect(page.getByText("Your jobs")).toBeVisible();

  const sample = path.resolve(process.cwd(), "..", "eval", "samples", "synthetic_rectangle_quadrant_clean.png");
  await page.getByLabel("Choose scan image").setInputFiles(sample);
  await page.getByRole("button", { name: "Upload and read page" }).click();
  await expect(page).toHaveURL(/\/review\//, { timeout: 30000 });
  await expect(page.getByText("Development fixture: not a real model result")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Source page" })).toBeVisible();
  await page.getByRole("button", { name: "Confirm all values" }).click();
  await expect(page.getByText("All values are confirmed.")).toBeVisible();
  await page.getByRole("button", { name: "Compute confirmed traverse" }).click();
  await expect(page).toHaveURL(/\/result\//, { timeout: 20000 });
  await expect(page.getByRole("heading", { name: "Raw and adjusted linework" })).toBeVisible();
  await expect(page.getByText(/exaggerated ×25/)).toBeVisible();
  await expect(page.getByText(/PRD Section 6/)).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download PDF report" }).click();
  expect((await download).suggestedFilename()).toMatch(/beaconcheck-.*\.pdf/);
});

test("confirm all stays disabled while an uncertain value is displayed", async ({ page }) => {
  await page.goto("/review/00000000-0000-4000-8000-000000000000?state=full");
  await expect(page.getByText("Development fixture: not a real model result")).toBeVisible();
  await expect(page.getByRole("button", { name: "Confirm all values" })).toBeDisabled();
  await expect(page.getByText("Uncertain · inspect").first()).toBeVisible();
});

test("production Next.js build refuses the development fixture flag", () => {
  const next = path.resolve(process.cwd(), "node_modules", "next", "dist", "bin", "next");
  const result = spawnSync(process.execPath, [next, "build"], {
    cwd: process.cwd(),
    encoding: "utf8",
    timeout: 60_000,
    env: { ...process.env, NODE_ENV: "production", BEACONCHECK_ENV: "development", TRAVERSE_ENV: "development" },
  });
  expect(`${result.stdout ?? ""}\n${result.stderr ?? ""}`).toContain("Production builds refuse development fixture mode");
  expect(result.status).not.toBe(0);
});
