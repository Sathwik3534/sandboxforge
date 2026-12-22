"use client";

import { AnimatePresence, m, useReducedMotion } from "framer-motion";
import { AlertTriangle, Check, Clock, Cpu, Loader2, X } from "lucide-react";
import { useEffect, useRef } from "react";
import { CopyButton, NumberTicker, ProgressRing, Sparkline } from "@/components/ui/primitives";
import { useApi, type JudgeState, type Phase } from "@/lib/hooks";
import { pop, shake, spring } from "@/lib/motion";
import { VERDICT_META, type Sample, type TestResult } from "@/lib/types";
import { cn, formatBytesKB, formatMs } from "@/lib/utils";

const ORDER: Phase[] = ["queued", "compiling", "running", "done"];

async function celebrate() {
  const confetti = (await import("canvas-confetti")).default;
  const colors = ["#00f0ff", "#ff2bd6", "#e6f6ff"];
  const base = { colors, shapes: ["square" as const], disableForReducedMotion: true, ticks: 220, scalar: 0.9 };
  confetti({ ...base, particleCount: 70, spread: 70, startVelocity: 42, origin: { x: 0.72, y: 0.55 } });
  window.setTimeout(() => confetti({ ...base, particleCount: 40, spread: 110, startVelocity: 30, origin: { x: 0.72, y: 0.5 } }), 180);
}

function Step({ label, state, children }: { label: string; state: "pending" | "active" | "done" | "failed"; children?: React.ReactNode }) {
  return (
    <m.li
      layout
      initial={{ opacity: 0, x: -10 }}
      animate={{ opacity: 1, x: 0 }}
      transition={spring.soft}
      className="relative flex gap-3 pb-5 last:pb-0"
    >
      <span className="relative mt-0.5 flex flex-col items-center">
        <span
          className={cn(
            "grid size-5 place-items-center rounded-full border text-[10px] transition-colors duration-300",
            state === "pending" && "border-border-strong text-fg-subtle",
            state === "active" && "border-accent bg-accent-soft text-accent [animation:var(--animate-pulse-ring)]",
            state === "done" && "border-success/40 bg-success-soft text-success",
            state === "failed" && "border-danger/40 bg-danger-soft text-danger",
          )}
        >
          {state === "done" ? <Check className="size-3" /> : state === "failed" ? <X className="size-3" /> : state === "active" ? <span className="size-1.5 rounded-full bg-current" /> : null}
        </span>
      </span>
      <div className="min-w-0 flex-1">
        <div className={cn("text-sm", state === "pending" ? "text-fg-subtle" : "text-fg")}>{label}</div>
        {children}
      </div>
    </m.li>
  );
}

function Chips({ total, tests, current, phase }: { total: number; tests: TestResult[]; current: number; phase: Phase }) {
  const byIndex = new Map(tests.map((t) => [t.index, t]));
  return (
    <div className="mt-2 flex flex-wrap gap-1.5" role="list" aria-label="Test cases">
      {Array.from({ length: total }).map((_, i) => {
        const t = byIndex.get(i);
        const ok = t?.verdict === "AC";
        const running = !t && i === current && phase === "running";
        return (
          <m.span
            key={i}
            role="listitem"
            aria-label={`Test ${i + 1}: ${t ? VERDICT_META[t.verdict].label : running ? "running" : "pending"}`}
            title={t ? `#${i + 1} ${t.verdict} · ${formatMs(t.time_ms)} · ${formatBytesKB(t.memory_kb)}` : `#${i + 1}`}
            initial={false}
            animate={{
              backgroundColor: t ? (ok ? "var(--success)" : "var(--danger)") : running ? "var(--accent-soft)" : "var(--surface-3)",
              scale: t ? [1.25, 1] : 1,
            }}
            transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
            className={cn(
              "relative grid h-6 min-w-8 place-items-center rounded-md px-1.5 font-mono text-[10px]",
              t ? "text-[var(--accent-fg)]" : "text-fg-subtle",
              running && "text-accent ring-1 ring-accent/40",
              t && !ok && "ring-2 ring-danger/40",
            )}
          >
            {running ? <Loader2 className="size-3 animate-spin" /> : i + 1}
          </m.span>
        );
      })}
    </div>
  );
}

function IOBlock({ label, text, tone }: { label: string; text: string; tone?: "danger" | "success" }) {
  return (
    <div className="min-w-0">
      <div className="mb-1 flex items-center justify-between text-[11px] uppercase tracking-wider text-fg-subtle">
        {label}
        <CopyButton text={text} label={`Copy ${label}`} />
      </div>
      <pre
        className={cn(
          "max-h-40 overflow-auto rounded-lg border bg-surface px-3 py-2 font-mono text-[12.5px] leading-5 whitespace-pre-wrap break-all",
          tone === "danger" ? "border-danger/30" : tone === "success" ? "border-success/30" : "border-border",
        )}
      >
        {text || <span className="text-fg-subtle">(empty)</span>}
      </pre>
    </div>
  );
}

export function VerdictPanel({
  state,
  submissionId,
  timeLimitMs,
  memoryLimitMb,
  samples,
  kind,
}: {
  state: JudgeState;
  submissionId: string | null;
  timeLimitMs: number;
  memoryLimitMb: number;
  samples: Sample[];
  kind: "submit" | "run";
}) {
  const reduce = useReducedMotion();
  const celebrated = useRef<string | null>(null);
  const { phase, verdict } = state;
  const accepted = phase === "done" && verdict === "AC";
  const failed = (phase === "done" && verdict && verdict !== "AC") || phase === "error";
  const dist = useApi<{ times: number[]; mine: number | null; beats: number | null }>(
    accepted && kind === "submit" && submissionId ? `/submissions/${submissionId}/runtime-distribution` : null,
  );

  useEffect(() => {
    if (accepted && submissionId && celebrated.current !== submissionId && !reduce) {
      celebrated.current = submissionId;
      void celebrate();
    }
  }, [accepted, submissionId, reduce]);

  if (phase === "idle") {
    return (
      <div className="grid h-full place-items-center p-8 text-center">
        <div>
          <div className="mx-auto mb-3 grid size-12 place-items-center rounded-2xl border border-border bg-surface-2">
            <Cpu className="size-5 text-fg-subtle" />
          </div>
          <p className="text-sm text-fg-muted">Run your code against the samples or submit it for judging.</p>
          <p className="mt-2 text-xs text-fg-subtle">
            <span className="kbd">Ctrl &apos;</span> run · <span className="kbd">Ctrl Enter</span> submit
          </p>
        </div>
      </div>
    );
  }

  const idx = ORDER.indexOf(phase === "error" ? "done" : phase);
  const stepState = (i: number, failedHere = false): "pending" | "active" | "done" | "failed" =>
    failedHere ? "failed" : idx > i || (phase === "done" && i === 3) ? "done" : idx === i ? "active" : "pending";
  const compileFailed = verdict === "CE";
  const failing = state.tests.find((t) => t.verdict !== "AC");
  const failingSample = failing && !failing.hidden && kind === "run" ? samples[failing.index] : undefined;
  const passed = state.tests.filter((t) => t.verdict === "AC").length;

  return (
    <div className="space-y-5 p-5" aria-live="polite">
      <ol>
        <Step label="Queued" state={stepState(0)} />
        <Step label={compileFailed ? "Compilation failed" : "Compiling"} state={stepState(1, compileFailed)}>
          {compileFailed && state.compileOutput && (
            <pre className="mt-2 max-h-56 overflow-auto rounded-lg border border-danger/30 bg-danger-soft/40 p-3 font-mono text-[12px] leading-5 whitespace-pre-wrap text-fg">
              {state.compileOutput}
            </pre>
          )}
        </Step>
        {!compileFailed && (
          <Step
            label={
              phase === "running"
                ? `Running test ${Math.min(state.current + 1, state.total)} / ${state.total}`
                : idx >= 3
                  ? `Ran ${state.tests.length} of ${state.total} tests`
                  : "Running tests"
            }
            state={stepState(2, !!failed && !!failing)}
          >
            {state.total > 0 && <Chips total={state.total} tests={state.tests} current={state.current} phase={phase} />}
          </Step>
        )}
      </ol>

      <AnimatePresence mode="wait">
        {(phase === "done" || phase === "error") && verdict && (
          <m.div key={verdict} variants={pop} initial="hidden" animate="show">
            <m.div
              animate={failed && !reduce ? shake : undefined}
              className={cn(
                "rounded-2xl border p-5",
                accepted ? "border-success/40 bg-success-soft shadow-[var(--glow-success)]" : "border-danger/30 bg-danger-soft",
                VERDICT_META[verdict].tone === "warning" && "border-warning/30 bg-warning-soft",
              )}
              data-testid="verdict"
              data-verdict={verdict}
            >
              <div className="flex items-center gap-3">
                <span
                  className={cn(
                    "grid size-9 place-items-center rounded-xl",
                    accepted ? "bg-success text-[var(--accent-fg)]" : VERDICT_META[verdict].tone === "warning" ? "bg-warning text-[var(--accent-fg)]" : "bg-danger text-[var(--accent-fg)]",
                  )}
                >
                  {accepted ? <Check className="size-5" /> : VERDICT_META[verdict].tone === "warning" ? <AlertTriangle className="size-5" /> : <X className="size-5" />}
                </span>
                <div>
                  <div className={cn("text-lg font-semibold", accepted ? "text-success" : VERDICT_META[verdict].tone === "warning" ? "text-warning" : "text-danger")}>
                    {VERDICT_META[verdict].label}
                  </div>
                  <div className="text-xs text-fg-muted">
                    {state.error ??
                      (compileFailed
                        ? "Fix the compiler errors above and try again."
                        : `${passed} / ${state.total} test cases passed${kind === "run" ? " (samples)" : ""}`)}
                  </div>
                </div>
              </div>

              {accepted && state.timeMs != null && (
                <div className="mt-5 grid gap-5 sm:grid-cols-2">
                  <ProgressRing
                    label="Runtime"
                    value={state.timeMs}
                    max={timeLimitMs}
                    display={formatMs(state.timeMs)}
                    tone="success"
                  />
                  <ProgressRing
                    label="Memory"
                    value={(state.memoryKb ?? 0) / 1024}
                    max={memoryLimitMb}
                    display={formatBytesKB(state.memoryKb)}
                  />
                </div>
              )}
              {accepted && kind === "submit" && dist.data && (
                <div className="mt-5 rounded-xl border border-border bg-surface p-4">
                  <div className="mb-2 flex items-baseline justify-between text-sm">
                    <span className="text-fg-muted">Runtime vs. accepted submissions</span>
                    {dist.data.beats != null && (
                      <span className="font-semibold">
                        beats <NumberTicker value={dist.data.beats} decimals={1} suffix="%" className="text-gradient" />
                      </span>
                    )}
                  </div>
                  <Sparkline values={dist.data.times} mine={dist.data.mine} width={320} />
                </div>
              )}
            </m.div>
          </m.div>
        )}
      </AnimatePresence>

      {failing && phase === "done" && (
        <m.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="space-y-3">
          <div className="flex items-center gap-2 text-sm">
            <span className="font-medium">Failing case #{failing.index + 1}</span>
            <span className="inline-flex items-center gap-1 text-xs text-fg-subtle">
              <Clock className="size-3" /> {formatMs(failing.time_ms)} · {formatBytesKB(failing.memory_kb)}
            </span>
          </div>
          {failing.hidden ? (
            <p className="rounded-lg border border-border bg-surface px-3 py-2 text-[13px] text-fg-muted">
              This is a hidden test case — its data is not revealed. {failing.message && <span className="text-fg">{failing.message}</span>}
            </p>
          ) : (
            <div className="grid gap-3">
              {failingSample && <IOBlock label="Input" text={failingSample.input} />}
              <div className="grid gap-3 md:grid-cols-2">
                {failingSample && <IOBlock label="Expected" text={failingSample.expected} tone="success" />}
                <IOBlock label="Your output" text={failing.stdout} tone="danger" />
              </div>
              {failing.message && <p className="font-mono text-xs text-danger">{failing.message}</p>}
              {failing.stderr && <IOBlock label="stderr" text={failing.stderr} />}
            </div>
          )}
        </m.div>
      )}
    </div>
  );
}
