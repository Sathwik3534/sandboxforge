// Lighthouse audit using Playwright's Chromium (works where chrome-launcher can't spawn Chrome).
//   node scripts/lighthouse.mjs [url] [out.json]
import { execFileSync } from "node:child_process";
import { chromium } from "@playwright/test";

const url = process.argv[2] ?? "http://localhost:3000/";
const out = process.argv[3] ?? "lighthouse.json";
const port = 9333;

const browser = await chromium.launch({ channel: "chromium", args: [`--remote-debugging-port=${port}`], headless: true });
try {
  execFileSync(
    process.platform === "win32" ? "npx.cmd" : "npx",
    ["-y", "lighthouse@12", url, `--port=${port}`, "--quiet", "--only-categories=performance,accessibility,best-practices,seo",
      "--output=json", `--output-path=${out}`, "--preset=desktop", "--max-wait-for-load=20000"],
    { stdio: "inherit", shell: process.platform === "win32" },
  );
} finally {
  await browser.close();
}
