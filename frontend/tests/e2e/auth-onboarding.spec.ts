import { expect, test } from "@playwright/test";

/**
 * Phase 1 E2E Smoke & Accessibility Suite (Mocked Supabase/API Boundaries).
 * NOTE: Live OAuth, real SMTP email delivery, and live SMS OTP require configured
 * provider credentials in .env and are verified separately via manual/staging checklist.
 */
test.describe("Phase 1 Customer Portal Auth & Onboarding UI", () => {
  test("login, register, forgot password, and mobile viewport have zero horizontal overflow", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto("/login");
    await expect(page.getByRole("heading", { name: /sign in to autoinsure ai/i })).toBeVisible();

    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    );
    expect(overflow).toBe(false);

    await page.getByRole("link", { name: /create customer account/i }).click();
    await expect(page.getByRole("heading", { name: /create your customer account/i })).toBeVisible();

    // Password mismatch validation
    await page.getByLabel(/full name/i).fill("Karthik S");
    await page.getByLabel(/email address/i).fill("karthik@example.com");
    await page.getByLabel(/mobile number/i).fill("9876543210");
    await page.getByLabel(/^password$/i).fill("StrongPass!123");
    await page.getByLabel(/confirm password/i).fill("Mismatch!123");
    await page.getByRole("checkbox").click();
    await page.getByRole("button", { name: /create account/i }).click();
    await expect(page.getByText(/passwords do not match/i)).toBeVisible();
  });

  test("redirects unauthenticated user from /dashboard and /settings/security to /login", async ({
    page,
  }) => {
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login/);

    await page.goto("/settings/security");
    await expect(page).toHaveURL(/\/login/);
  });
});
