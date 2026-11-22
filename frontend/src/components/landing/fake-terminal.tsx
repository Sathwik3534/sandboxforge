"use client";

import { AnimatePresence, m, useReducedMotion } from "framer-motion";
import { useEffect, useState } from "react";
import { spring } from "@/lib/motion";

const CODE = [
  [{ t: "def ", c: "kw" }, { t: "two_sum", c: "fn" }, { t: "(nums, target):", c: "" }],
  [{ t: "    seen = {}", c: "" }],
  [{ t: "    for ", c: "kw" }, { t: "i, x ", c: "" }, { t: "in ", c: "kw" }, { t: "enumerate(nums):", c: "" }],
  [{ t: "        if ", c: "kw" }, { t: "target - x ", c: "" }, { t: "in ", c: "kw" }, { t: "seen:", c: "" }],
  [{ t: "            return ", c: "kw" }, { t: "seen[target - x], i", c: "" }],
  [{ t: "        seen[x] = i", c: "" }],
];
const FULL = CODE.map((l) => l.map((s) => s.t).join(""));
const TOTAL_CHARS = FULL.reduce((a, l) => a + l.length + 1, 0);

const STEPS = [
  { label: "queued", detail: "lane=submit · position 1", ms: 380 },
  { label: "compiling", detail: "python3 -I · ast ok", ms: 520 },
  { label: "sandbox", detail: "uid 10001 · caps=0 · net=none · ro-rootfs", ms: 520 },
  { label: "running", detail: "9 tests · fresh container each", ms: 0 },
];

const COLORS: Record<string, string> = { kw: "text-[#c4b5fd]", fn: "text-[#67e8f9]", "": "text-fg" };

export function FakeTerminal() {
  const reduce = useReducedMotion();
  const [chars, setChars] = useState(reduce ? TOTAL_CHARS : 0);
  const [step, setStep] = useState(reduce ? STEPS.length : -1);
  const [tests, setTests] = useState(reduce ? 9 : 0);
  const [cycle, setCycle] = useState(0);

  useEffect(() => {
    if (reduce) return;
    let alive = true;
    const timers: number[] = [];
    const at = (ms: number, f: () => void) => timers.push(window.setTimeout(() => alive && f(), ms));
    setChars(0);
    setStep(-1);
    setTests(0);
    let t = 300;
    for (let i = 1; i <= TOTAL_CHARS; i++) {
      t += FULL.join("\n")[i - 1] === "\n" ? 120 : 22 + Math.random() * 30;
      at(t, () => setChars(i));
    }
    t += 400;
    STEPS.forEach((s, i) => {
      at(t, () => setStep(i));
      t += s.ms;
    });
    for (let i = 1; i <= 9; i++) {
      t += 140;
      at(t, () => setTests(i));
    }
    t += 300;
    at(t, () => setStep(STEPS.length));
    at(t + 4200, () => setCycle((c) => c + 1));
    return () => {
      alive = false;
      timers.forEach(clearTimeout);
    };
  }, [cycle, reduce]);

  // render typed code
  let remaining = chars;
  const lines = CODE.map((segs, li) => {
    const out: React.ReactNode[] = [];
    for (const [si, s] of segs.entries()) {
      if (remaining <= 0) break;
      const take = s.t.slice(0, remaining);
      remaining -= take.length;
      out.push(
        <span key={si} className={COLORS[s.c]}>
          {take}
        </span>,
      );
    }
    remaining -= 1; // newline
    return { li, out, done: remaining >= 0 };
  });
  const typing = chars < TOTAL_CHARS;

  return (
    <div className="glass relative overflow-hidden rounded-2xl bg-bg-elevated/70 shadow-lg" role="img" aria-label="Animated demo: a two-sum solution is typed, queued, compiled, run in a sandbox and accepted.">
      <div className="flex items-center gap-2 border-b border-border px-4 py-3">
        <span className="size-3 rounded-full bg-[#ff5f57]" />
        <span className="size-3 rounded-full bg-[#febc2e]" />
        <span className="size-3 rounded-full bg-[#28c840]" />
        <span className="ml-3 font-mono text-xs text-fg-subtle">solution.py — sandboxforge</span>
      </div>
      <div className="grid gap-0 font-mono text-[13px] leading-6 md:grid-cols-[1fr]">
        <pre className="min-h-[170px] px-5 pt-4" aria-hidden>
          {lines.map(({ li, out }) => (
            <div key={li} className="flex">
              <span className="mr-4 w-4 select-none text-right text-fg-subtle/60">{li + 1}</span>
              <span>
                {out}
                {typing && li === lines.findIndex((l) => !l.done) && (
                  <span className="ml-px inline-block h-4 w-[7px] translate-y-[3px] bg-accent [animation:var(--animate-caret)]" />
                )}
              </span>
            </div>
          ))}
        </pre>
        <div className="min-h-[232px] border-t border-border bg-surface px-5 py-4" aria-hidden>
          <AnimatePresence initial={false}>
            {STEPS.map(
              (s, i) =>
                step >= i && (
                  <m.div
                    key={`${cycle}-${s.label}`}
                    initial={{ opacity: 0, x: -8 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={spring.soft}
                    className="flex items-center gap-2 text-fg-muted"
                  >
                    <span className={step === i && step < STEPS.length ? "text-accent" : "text-success"}>
                      {step === i && step < STEPS.length ? "●" : "✓"}
                    </span>
                    <span className="text-fg">{s.label}</span>
                    <span className="truncate text-fg-subtle">{s.detail}</span>
                  </m.div>
                ),
            )}
          </AnimatePresence>
          {step >= 3 && (
            <div className="mt-2 flex gap-1.5 pl-5">
              {Array.from({ length: 9 }).map((_, i) => (
                <m.span
                  key={`${cycle}-${i}`}
                  initial={false}
                  animate={{
                    backgroundColor: i < tests ? "var(--success)" : "var(--surface-3)",
                    scale: i === tests - 1 ? [1, 1.35, 1] : 1,
                  }}
                  transition={{ duration: 0.3 }}
                  className="h-2.5 w-5 rounded-full"
                />
              ))}
            </div>
          )}
          <AnimatePresence>
            {step >= STEPS.length && (
              <m.div
                key={`ac-${cycle}`}
                initial={{ opacity: 0, y: 6, scale: 0.98 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                transition={spring.bouncy}
                className="mt-3 inline-flex items-center gap-2 rounded-lg border border-success/30 bg-success-soft px-3 py-1.5 text-success shadow-[var(--glow-success)]"
              >
                <span className="font-semibold">✓ Accepted</span>
                <span className="text-fg-muted">· 9/9 · 41 ms · 6.8 MB · beats 92%</span>
              </m.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </div>
  );
}
