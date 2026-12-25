import { expect, test } from "@playwright/test";
import { needs, paperOf } from "../components/film";
import { expectAccessible, signIn } from "./helpers";

test("strips get the standard colours and short labels", () => {
  expect(["INT. BAR - DAY", "EXT. ROAD — DAY", "INT. BAR - NIGHT", "EXT. GORGE — EVENING", "EXT. ROOF - DAWN", "INT. NIGHTCLUB - DAY", ""].map(paperOf))
    .toEqual(["int-day", "ext-day", "int-night", "ext-night", "dawn", "int-day", "int-day"]);
  expect(needs(["Forecast wind 32.5 km/h exceeds the 25 km/h limit for high fall.", "Only 0 of 2 required crew sign-offs.",
    "Missing required equipment: crash pad, safety harness.", "Something new."]))
    .toEqual(["Wind 32.5 / 25 km/h", "Sign-offs 0 / 2", "Crash pad", "Safety harness", "Something new."]);
});

test("a signed-out visitor is sent to sign in and then back", async ({ page }) => {
  await page.goto("/schedule");
  await expect(page).toHaveURL(/login\?next=%2Fschedule/);
  await page.getByLabel("Email").fill("ad@demo.cineops");
  await page.getByLabel("Password").fill("wrong");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "do not match" })).toBeVisible();
  await page.getByLabel("Password").fill("e2e password 2026");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/schedule$/);
});

test("a blocked scene is fixed, approved, and lapses when it changes", async ({ page }) => {
  await signIn(page, "ad");
  await page.goto("/schedule");
  await page.getByRole("button", { name: "Check all scenes" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Checked 6 scenes: 4 approved, 2 blocked." })).toBeVisible();

  await page.getByRole("link", { name: "SCENE 5" }).click();
  await expect(page.locator("dl > div").filter({ hasText: "Oxygen onset" })).toContainText("Missing");
  await expect(page.getByRole("button", { name: "Override" })).toHaveCount(0); // not this role's call

  await page.getByRole("button", { name: "Edit scene" }).click();
  await page.getByLabel("Oxygen onset confirmed").check();
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("changed after the last check")).toBeVisible();
  await page.getByRole("button", { name: "Run check" }).click();
  await expect(page.getByText("Every requirement met")).toBeVisible();

  await page.getByRole("button", { name: "Edit scene" }).click();
  await page.getByLabel("Forecast wind (km/h)").fill("80");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("changed after the last check")).toBeVisible();
});

test("a safety lead overrides with a reason that stays on the record", async ({ page }) => {
  await signIn(page, "safety");
  await page.goto("/schedule");
  await page.getByRole("link", { name: "SCENE 3" }).click();
  await page.getByRole("button", { name: /Run check|Check again/ }).click();
  await page.getByRole("button", { name: "Override" }).click();
  await page.getByLabel("Why is it safe to go ahead?").fill("Rehearsed with a second pad and a medic from 07:00");
  await page.getByRole("button", { name: "Override and approve" }).click();
  await expect(page.getByText("Overridden by Alex (Safety Lead): Rehearsed")).toBeVisible();
  await expect(page.getByText("by override, Alex (Safety Lead)")).toBeVisible();
});

test("an admin invites someone, who sets a password and gets only their role's abilities", async ({ page, browser }) => {
  await signIn(page, "admin");
  await page.goto("/admin?tab=people");
  await page.getByRole("button", { name: "Add person" }).click();
  await page.getByLabel("Name").fill("Noor");
  await page.getByLabel("Email").fill(`noor-${Date.now()}@demo.cineops`);
  await page.getByRole("button", { name: "Add and create link" }).click();
  const link = await page.getByLabel("Link", { exact: true }).inputValue();

  const context = await browser.newContext({ baseURL: "http://localhost:3200" });
  const invited = await context.newPage();
  await invited.goto(link);
  await invited.getByLabel("New password").fill("noor has a password");
  await invited.getByLabel("Repeat it").fill("noor has a password");
  await invited.getByRole("button", { name: "Save and sign in" }).click();
  await expect(invited).toHaveURL(/dashboard/);
  await expect(invited.getByRole("link", { name: "Admin" })).toHaveCount(0);
  await invited.goto("/admin");
  await expect(invited.getByText("Only admins can use this page.")).toBeVisible();
  await invited.goto("/schedule");
  await expect(invited.getByRole("link", { name: "SCENE 1" })).toBeVisible();
  await expect(invited.getByRole("button", { name: "Check all scenes" })).toHaveCount(0);
  await context.close();
});

test("AI features without a key say so instead of inventing a result", async ({ page }) => {
  await signIn(page, "dir");
  await page.goto("/assistant");
  await page.getByLabel("Message").fill("Which scenes are blocked?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "no Gemini API key" })).toBeVisible();
  await expect(page.getByLabel("Message")).toHaveValue("Which scenes are blocked?");

  await page.goto("/intake");
  await page.getByLabel("Screenplay").setInputFiles({ name: "script.txt", mimeType: "text/plain", buffer: Buffer.from("EXT. ROOF - DAY\nRavi jumps to the next building.\n".repeat(5)) });
  await page.getByRole("button", { name: "Upload and read" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "no Gemini API key" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("alert").filter({ hasText: "no Gemini API key" })).toBeVisible();

  await page.goto("/dailies");
  await page.getByLabel("Video").setInputFiles({ name: "take.mp4", mimeType: "video/mp4", buffer: Buffer.alloc(12_000_000) });
  await page.getByRole("button", { name: "Upload take" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "no Gemini API key" })).toBeVisible({ timeout: 20_000 });
  await expect(page.locator("video")).toBeVisible();

  await page.goto("/rehearsal"); // also proves WebSockets get through the web server
  await page.getByLabel("Use my microphone").uncheck();
  await page.getByRole("button", { name: "Start rehearsal" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "no Gemini API key" })).toBeVisible();
});

test("signing out ends the session", async ({ page }) => {
  await signIn(page, "actor");
  await page.getByText("Account", { exact: true }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/login/);
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/login/);
});

test("every screen loads cleanly and passes the accessibility rules in both themes", async ({ page }) => {
  test.setTimeout(180_000);
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(`${page.url()} ${e.message}`));
  page.on("console", (m) => m.type() === "error" && !/40[14]/.test(m.text()) && problems.push(`${page.url()} ${m.text()}`));
  for (const path of ["/", "/login", "/forgot-password", "/set-password", "/terms", "/privacy", "/nowhere"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expectAccessible(page);
  }
  await signIn(page, "admin");
  await page.goto("/schedule");
  const scene = await page.getByRole("link", { name: "SCENE 1" }).getAttribute("href");
  for (const theme of ["dark", "light"]) {
    await page.evaluate((t) => localStorage.setItem("theme", t), theme);
    for (const path of ["/dashboard", "/schedule", `${scene}`, `${scene}?tab=storyboard`, `${scene}?tab=audio`, `${scene}?tab=script`, "/intake", "/actors",
      "/rehearsal", "/dailies", "/assistant", "/estimate", "/settings", "/admin", "/admin?tab=people", "/admin?tab=productions", "/admin?tab=activity", "/admin?tab=system"]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.getByText("Loading", { exact: true })).toHaveCount(0);
      await expectAccessible(page);
    }
  }
  expect(problems).toEqual([]);
});
