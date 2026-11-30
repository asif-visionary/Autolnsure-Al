import { expect, test } from "@playwright/test";

test.describe("Phase 4 Claims Protected E2E", () => {
  test("claims listing and claim wizard routes require authentication", async ({ page }) => {
    await page.goto("/claims");
    await expect(page).toHaveURL(/\/login/);

    await page.goto("/claims/new");
    await expect(page).toHaveURL(/\/login/);
  });
});
