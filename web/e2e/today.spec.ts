import { expect, test } from "@playwright/test";

import { todayFixture } from "../src/services/CalendarSpreadsTrading/fixtures";

for (const [name, viewport] of [
  ["desktop", { width: 1280, height: 900 }],
  ["phone", { width: 390, height: 844 }],
] as const) {
  test(`today renders without horizontal overflow on ${name}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.route("**/api/CalendarSpreadsTrading/today", (r) => r.fulfill({ json: todayFixture }));
    await page.goto("/CalendarSpreadsTrading/today");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Contango carry");
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    );
    expect(overflow).toBeLessThanOrEqual(0);
    const tick = page.locator("svg text").first();
    expect(
      await tick.evaluate((el) => parseFloat(getComputedStyle(el).fontSize)),
    ).toBeGreaterThanOrEqual(12);
  });
}

test("landing links to the service by display name", async ({ page }) => {
  await page.route("**/api/CalendarSpreadsTrading/today", (r) => r.fulfill({ json: todayFixture }));
  await page.goto("/");
  await page.getByRole("link", { name: "Calendar Spreads Trading" }).click();
  await expect(page).toHaveURL(/\/CalendarSpreadsTrading\/today$/);
});
