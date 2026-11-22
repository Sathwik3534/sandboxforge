import { expect, test, type Page } from "@playwright/test";

const PASSWORD = "e2e-password-123";

const ACCEPTED = `import sys
t = list(map(int, sys.stdin.read().split()))
n = t[0]; a = t[1:1+n]; g = t[1+n]
seen = {}
for i, x in enumerate(a):
    if g - x in seen:
        print(seen[g - x], i); break
    seen.setdefault(x, i)
`;
const WRONG = `print("0 1")\n`;

function uniqueUser() {
  const id = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  return { username: `e2e_${id}`, email: `e2e_${id}@example.com` };
}

async function signUp(page: Page) {
  const u = uniqueUser();
  await page.goto("/signup");
  await page.waitForLoadState("networkidle");
  await page.getByLabel("Email").fill(u.email);
  await page.getByLabel("Username").fill(u.username);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByTestId("auth-submit").click();
  await expect(page).toHaveURL(/\/problems$/);
  return u;
}

async function submitCode(page: Page, code: string) {
  await page.goto("/problems/two-sum");
  // Monaco is loaded lazily; wait until the global API and a model exist.
  await page.waitForFunction(() => (window as unknown as { monaco?: { editor: { getModels(): unknown[] } } }).monaco?.editor.getModels().length);
  await page.getByTestId("language-select").selectOption("python");
  await page.evaluate((src) => {
    (window as unknown as { monaco: { editor: { getModels(): { setValue(v: string): void }[] } } }).monaco.editor
      .getModels()[0]
      .setValue(src);
  }, code);
  await page.getByTestId("submit").click();
  return page.getByTestId("verdict");
}

test("sign up, sign out and sign back in", async ({ page }) => {
  const u = await signUp(page);
  await page.getByRole("button", { name: u.username }).click();
  await page.getByRole("menuitem", { name: "Sign out" }).click();
  await expect(page.getByRole("link", { name: "Sign in" })).toBeVisible();

  await page.goto("/login");
  await page.waitForLoadState("networkidle");
  await page.getByLabel("Email or username").fill(u.username);
  await page.getByLabel("Password").fill("wrong-password");
  await expect(page.getByLabel("Email or username")).toHaveValue(u.username);
  await page.getByTestId("auth-submit").click();
  await expect(page.getByRole("alert").filter({ hasText: /invalid credentials/i })).toBeVisible();

  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByTestId("auth-submit").click();
  await expect(page).toHaveURL(/\/problems$/);
  await expect(page.getByRole("button", { name: u.username })).toBeVisible();
});

test("submit an accepted solution and watch the live verdict", async ({ page }) => {
  await signUp(page);
  const verdict = await submitCode(page, ACCEPTED);
  await expect(page.getByText(/Running test|Ran \d+ of/)).toBeVisible();
  await expect(verdict).toHaveAttribute("data-verdict", "AC");
  await expect(verdict).toContainText("Accepted");
  await expect(page.getByText("Runtime", { exact: true })).toBeVisible();
});

test("submit a wrong answer and see the failing case", async ({ page }) => {
  await signUp(page);
  const verdict = await submitCode(page, WRONG);
  await expect(verdict).toHaveAttribute("data-verdict", "WA");
  await expect(verdict).toContainText("Wrong Answer");
  await expect(page.getByText(/Failing case #\d+/)).toBeVisible();
});
