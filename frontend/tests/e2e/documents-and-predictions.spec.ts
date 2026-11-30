import { expect, test } from "@playwright/test";

test("unauthenticated access to /documents redirects to /login", async ({ page }) => {
  await page.goto("/documents");
  await expect(page).toHaveURL(/\/login/);
});
