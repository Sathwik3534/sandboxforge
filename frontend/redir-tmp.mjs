import { chromium } from "@playwright/test";
const b=await chromium.launch(); const id=Date.now().toString(36);
const c=await b.newContext(); const p=await c.newPage(); await p.route("**/evil.example/**",r=>r.fulfill({body:"EVIL"}));
await p.goto("http://localhost:3000/signup?next="+encodeURIComponent("/\\evil.example/x")); await p.waitForLoadState("networkidle");
await p.getByLabel("Email").fill(id+"@example.com"); await p.getByLabel("Username").fill("rd_"+id); await p.getByLabel("Password").fill("pentest-pass-1"); await p.getByTestId("auth-submit").click(); await p.waitForTimeout(3500);
console.log((p.url().includes("evil")?"VULN ":"ok   ")+"open redirect after login ->",p.url()); await b.close();
