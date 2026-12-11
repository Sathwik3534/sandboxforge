// Capture marketing/README screenshots from a running stack.
//   node scripts/screenshots.mjs [baseUrl] [outDir]
import { mkdirSync } from "node:fs";
import { chromium } from "@playwright/test";

const base = process.argv[2] ?? "http://localhost:3000";
const out = process.argv[3] ?? "../docs/img";
mkdirSync(out, { recursive: true });

const ACCEPTED = `import sys

def two_sum(nums, target):
    seen = {}
    for i, x in enumerate(nums):
        if target - x in seen:
            return seen[target - x], i
        seen[x] = i

t = list(map(int, sys.stdin.read().split()))
n = t[0]
print(*two_sum(t[1:1 + n], t[1 + n]))
`;

const browser = await chromium.launch();
const VIEW = { viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 2 };
const ctx = await browser.newContext({ ...VIEW, colorScheme: "dark" });
const page = await ctx.newPage();

// 1. Landing (dark) with the fake terminal showing "Accepted"
await page.goto(base + "/");
await page.getByText("✓ Accepted").waitFor({ timeout: 40_000 });
await page.waitForTimeout(600);
await page.screenshot({ path: `${out}/landing-dark.png` });
console.log("landing-dark.png");

// 2. Problem workspace: submit an accepted solution, capture verdict + confetti
const id = Date.now().toString(36);
await page.goto(base + "/signup");
await page.waitForLoadState("networkidle");
await page.getByLabel("Email").fill(`demo_${id}@example.com`);
await page.getByLabel("Username").fill(`ada_${id}`.slice(0, 32));
await page.getByLabel("Password").fill("screenshot-demo-pw-1");
await page.getByTestId("auth-submit").click();
await page.waitForURL(/\/problems$/);
await page.waitForTimeout(1500);
await page.screenshot({ path: `${out}/problems.png` });
console.log("problems.png");

await page.goto(base + "/problems/two-sum");
await page.waitForFunction(() => window.monaco?.editor.getModels().length);
await page.getByTestId("language-select").selectOption("python");
await page.evaluate((src) => window.monaco.editor.getModels()[0].setValue(src), ACCEPTED);
await page.getByTestId("submit").click();
await page.locator('[data-testid="verdict"][data-verdict="AC"]').waitFor({ timeout: 90_000 });
await page.waitForTimeout(900); // confetti in flight, rings animating
await page.screenshot({ path: `${out}/workspace-accepted.png` });
console.log("workspace-accepted.png");

// 3. Leaderboard
await page.goto(base + "/leaderboard");
await page.waitForTimeout(2500);
await page.screenshot({ path: `${out}/leaderboard.png` });
console.log("leaderboard.png");

// 4. Landing in the light theme
const lightCtx = await browser.newContext({ ...VIEW, colorScheme: "light" });
const light = await lightCtx.newPage();
await light.goto(base + "/");
await light.getByText("✓ Accepted").waitFor({ timeout: 40_000 });
await light.waitForTimeout(600);
await light.screenshot({ path: `${out}/landing-light.png` });
console.log("landing-light.png");

await browser.close();
