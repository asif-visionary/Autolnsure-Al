import { expect, test } from "@playwright/test";

test.describe("Phase 3 Vehicles & Policies Protected E2E", () => {
  test("vehicles and policies routes require authentication", async ({ page }) => {
    await page.goto("/vehicles");
    await expect(page).toHaveURL(/\/login/);

    await page.goto("/policies");
    await expect(page).toHaveURL(/\/login/);

    await page.goto("/policies/quotes");
    await expect(page).toHaveURL(/\/login/);
  });
});
