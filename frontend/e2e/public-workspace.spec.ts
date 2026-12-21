import { expect, test, type Page } from "@playwright/test";

async function openPublicWorkspace(page: Page) {
  await page.route("**/api/v1/auth/me/", (route) =>
    route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ detail: "Authentication required." }) }),
  );
  await page.route("**/api/v1/health/", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ status: "ok", application: "ok", database: "ok" }),
    }),
  );
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Welcome back." })).toBeVisible();
}

test.describe("public authentication interface", () => {
  test("shows labelled login controls and student onboarding actions", async ({ page }) => {
    await openPublicWorkspace(page);

    await expect(page.getByLabel("Username or student ID")).toBeVisible();
    await expect(page.getByLabel("Password", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Create a student account" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Check registration status" })).toBeVisible();
  });

  test("skip link moves the user to the main authentication content", async ({ page }) => {
    await openPublicWorkspace(page);
    await page.keyboard.press("Tab");
    const skipLink = page.getByRole("link", { name: "Skip to main content" });
    await expect(skipLink).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/#auth-content$/);
  });

  test("password visibility control changes the password input type", async ({ page }) => {
    await openPublicWorkspace(page);
    const password = page.getByLabel("Password", { exact: true });
    await expect(password).toHaveAttribute("type", "password");
    await page.getByRole("button", { name: "Show password" }).click();
    await expect(password).toHaveAttribute("type", "text");
    await page.getByRole("button", { name: "Hide password" }).click();
    await expect(password).toHaveAttribute("type", "password");
  });

  test("student registration exposes every required identity and password field", async ({ page }) => {
    await openPublicWorkspace(page);
    await page.getByRole("button", { name: "Create a student account" }).click();

    await expect(page.getByRole("heading", { name: "Create your account." })).toBeVisible();
    for (const label of [
      "Official student ID",
      "Full name",
      "Gender value in official roster",
      "Department",
      "Batch",
      "Choose a password",
      "Confirm password",
    ]) {
      await expect(page.getByLabel(label)).toBeVisible();
    }
  });

  test("registration status form is reachable and has a labelled reference field", async ({ page }) => {
    await openPublicWorkspace(page);
    await page.getByRole("button", { name: "Check registration status" }).click();
    await expect(page.getByRole("heading", { name: "Check your status." })).toBeVisible();
    await expect(page.getByLabel("Registration reference")).toBeVisible();
  });

  for (const width of [375, 768, 1280]) {
    test(`does not create horizontal page overflow at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await openPublicWorkspace(page);
      const dimensions = await page.evaluate(() => ({
        clientWidth: document.documentElement.clientWidth,
        scrollWidth: document.documentElement.scrollWidth,
      }));
      expect(dimensions.scrollWidth).toBeLessThanOrEqual(dimensions.clientWidth + 1);
    });
  }
});
