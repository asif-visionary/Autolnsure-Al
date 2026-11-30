import { expect, test } from "@playwright/test";

test.describe("Phase 2 Customer Dashboard & Profile Management E2E", () => {
  test("dashboard route requires authentication and redirects to /login", async ({ page }) => {
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login/);
  });

  test("profile route requires authentication and redirects to /login", async ({ page }) => {
    await page.goto("/profile");
    await expect(page).toHaveURL(/\/login/);
  });
});
