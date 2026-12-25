import { expect, test } from "@playwright/test";
import { expectAccessible, signIn } from "./helpers";

test("the app is usable on a phone", async ({ page }) => {
  await signIn(page, "ad");
  await page.getByRole("button", { name: "Menu", exact: true }).click();
  await expectAccessible(page);
  await page.getByRole("dialog").getByRole("link", { name: "Schedule" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByRole("link", { name: "SCENE 2" }).click();
  await page.getByRole("button", { name: /Run check|Check again/ }).click();
  await expect(page.getByText("Every requirement was met")).toBeVisible();
  for (const path of ["/", "/dashboard", "/schedule", "/rehearsal", "/dailies", "/assistant", "/actors", "/settings", "/estimate", "/intake"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `${path} scrolls sideways`).toBeLessThanOrEqual(0);
  }
});
