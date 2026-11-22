"use client";

import { m, useInView, useMotionValue, useReducedMotion, useSpring, useTransform, animate } from "framer-motion";
import { Check, Copy } from "lucide-react";
import { forwardRef, useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { spring } from "@/lib/motion";
import type { Difficulty, VerdictCode } from "@/lib/types";
import { VERDICT_META } from "@/lib/types";

/* ------------------------------------------------------------------ Card */
export const Card = forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement> & { interactive?: boolean }>(
  ({ className, interactive, ...props }, ref) => (
    <div
      ref={ref}
      className={cn(
        "glass rounded-[var(--radius-lg)]",
        interactive &&
          "transition-[transform,box-shadow,border-color] duration-[var(--dur-base)] ease-[var(--ease-out)] hover:-translate-y-0.5 hover:border-border-strong hover:shadow-[var(--glow)] motion-reduce:hover:translate-y-0",
        className,
      )}
      {...props}
    />
  ),
);
Card.displayName = "Card";

/* ------------------------------------------------------------------ Input */
export const Input = forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement> & { label?: string }>(
  ({ className, label, id, ...props }, ref) => (
    <label className="block space-y-1.5" htmlFor={id}>
      {label && <span className="text-[13px] font-medium text-fg-muted">{label}</span>}
      <div className="gradient-ring rounded-[var(--radius-md)]">
        <input
          ref={ref}
          id={id}
          className={cn(
            "h-10 w-full rounded-[var(--radius-md)] border border-border bg-surface px-3 text-sm text-fg placeholder:text-fg-subtle outline-none transition-colors focus:border-transparent focus:bg-surface-2",
            className,
          )}
          {...props}
        />
      </div>
    </label>
  ),
);
Input.displayName = "Input";

/* ------------------------------------------------------------------ Badges */
const DIFF: Record<Difficulty, string> = {
  easy: "text-easy bg-[color-mix(in_oklab,var(--easy)_12%,transparent)] border-[color-mix(in_oklab,var(--easy)_30%,transparent)]",
  medium:
    "text-medium bg-[color-mix(in_oklab,var(--medium)_12%,transparent)] border-[color-mix(in_oklab,var(--medium)_30%,transparent)]",
  hard: "text-hard bg-[color-mix(in_oklab,var(--hard)_12%,transparent)] border-[color-mix(in_oklab,var(--hard)_30%,transparent)]",
};

export function DifficultyBadge({ d, className }: { d: Difficulty; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex h-6 items-center rounded-full border px-2.5 text-xs font-medium capitalize",
        DIFF[d],
        className,
      )}
    >
      {d}
    </span>
  );
}

const TONE = {
  success: "text-success bg-success-soft border-success/30",
  danger: "text-danger bg-danger-soft border-danger/30",
  warning: "text-warning bg-warning-soft border-warning/30",
};

export function VerdictBadge({ v, short, className }: { v: VerdictCode | null; short?: boolean; className?: string }) {
  if (!v) return <span className="text-xs text-fg-subtle">Pending</span>;
  const meta = VERDICT_META[v];
  return (
    <span
      className={cn(
        "inline-flex h-6 items-center gap-1 rounded-full border px-2.5 text-xs font-medium",
        TONE[meta.tone],
        className,
      )}
      title={meta.label}
    >
      {short ? v : meta.label}
    </span>
  );
}

export function Tag({ children }: { children: React.ReactNode }) {
  return (
    <span className="inline-flex h-6 items-center rounded-md border border-border bg-surface px-2 font-mono text-[11px] text-fg-muted">
      {children}
    </span>
  );
}

/* ------------------------------------------------------------------ Skeleton */
export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("skeleton h-4", className)} aria-hidden />;
}

/* ------------------------------------------------------------------ Number ticker */
export function NumberTicker({
  value,
  decimals = 0,
  suffix = "",
  className,
  duration = 1.1,
}: {
  value: number;
  decimals?: number;
  suffix?: string;
  className?: string;
  duration?: number;
}) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, margin: "-40px" });
  const reduce = useReducedMotion();
  const mv = useMotionValue(0);
  const text = useTransform(mv, (v) => `${v.toLocaleString(undefined, { maximumFractionDigits: decimals, minimumFractionDigits: decimals })}${suffix}`);
  useEffect(() => {
    if (!inView) return;
    if (reduce) {
      mv.set(value);
      return;
    }
    const ctl = animate(mv, value, { duration, ease: [0.16, 1, 0.3, 1] });
    return () => ctl.stop();
  }, [inView, value, reduce, duration, mv]);
  return (
    <m.span ref={ref} className={cn("tabular-nums", className)} aria-label={`${value}${suffix}`}>
      {text}
    </m.span>
  );
}

/* ------------------------------------------------------------------ Progress ring */
export function ProgressRing({
  value,
  max,
  label,
  display,
  tone = "accent",
  size = 76,
}: {
  value: number;
  max: number;
  label: string;
  display: string;
  tone?: "accent" | "success" | "warning" | "danger";
  size?: number;
}) {
  const stroke = 6;
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const pct = Math.min(1, max > 0 ? value / max : 0);
  const color = { accent: "url(#sf-ring)", success: "var(--success)", warning: "var(--warning)", danger: "var(--danger)" }[tone];
  return (
    <div className="flex items-center gap-3" role="img" aria-label={`${label}: ${display} of ${max}`}>
      <svg width={size} height={size} className="-rotate-90">
        <defs>
          <linearGradient id="sf-ring" x1="0" x2="1">
            <stop offset="0%" stopColor="var(--accent-from)" />
            <stop offset="100%" stopColor="var(--accent-to)" />
          </linearGradient>
        </defs>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--surface-3)" strokeWidth={stroke} />
        <m.circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke={color}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={c}
          initial={{ strokeDashoffset: c }}
          animate={{ strokeDashoffset: c * (1 - pct) }}
          transition={{ duration: 1, ease: [0.16, 1, 0.3, 1] }}
        />
      </svg>
      <div>
        <div className="text-[11px] uppercase tracking-wider text-fg-subtle">{label}</div>
        <div className="font-mono text-lg font-semibold tabular-nums">{display}</div>
        <div className="text-[11px] text-fg-subtle">{Math.round(pct * 100)}% of limit</div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ Sparkline */
export function Sparkline({ values, mine, width = 220, height = 48 }: { values: number[]; mine?: number | null; width?: number; height?: number }) {
  if (values.length < 2) {
    return <div className="text-xs text-fg-subtle">Not enough accepted runs yet to compare.</div>;
  }
  // histogram-ish density curve of runtimes
  const bins = 24;
  const lo = Math.min(...values);
  const hi = Math.max(...values, lo + 1);
  const counts = new Array(bins).fill(0);
  for (const v of values) counts[Math.min(bins - 1, Math.floor(((v - lo) / (hi - lo)) * bins))]++;
  const maxC = Math.max(...counts);
  const pts = counts.map((cnt, i) => [(i / (bins - 1)) * width, height - 4 - (cnt / maxC) * (height - 10)]);
  const d = pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const area = `${d} L${width},${height} L0,${height} Z`;
  const mx = mine != null ? ((Math.min(Math.max(mine, lo), hi) - lo) / (hi - lo)) * width : null;
  return (
    <svg width={width} height={height} className="overflow-visible" aria-label="Runtime distribution">
      <defs>
        <linearGradient id="spark-fill" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor="var(--accent-from)" stopOpacity="0.35" />
          <stop offset="100%" stopColor="var(--accent-from)" stopOpacity="0" />
        </linearGradient>
      </defs>
      <m.path d={area} fill="url(#spark-fill)" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.6 }} />
      <m.path
        d={d}
        fill="none"
        stroke="var(--accent)"
        strokeWidth={1.6}
        initial={{ pathLength: 0 }}
        animate={{ pathLength: 1 }}
        transition={{ duration: 1.1, ease: [0.16, 1, 0.3, 1] }}
      />
      {mx != null && (
        <m.g initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.8 }}>
          <line x1={mx} x2={mx} y1={0} y2={height} stroke="var(--accent-to)" strokeDasharray="3 3" />
          <circle cx={mx} cy={4} r={3.5} fill="var(--accent-to)" />
        </m.g>
      )}
    </svg>
  );
}

/* ------------------------------------------------------------------ Copy button */
export function CopyButton({ text, className, label = "Copy" }: { text: string; className?: string; label?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      aria-label={done ? "Copied" : label}
      onClick={async () => {
        await navigator.clipboard.writeText(text);
        setDone(true);
        window.setTimeout(() => setDone(false), 1400);
      }}
      className={cn(
        "relative inline-flex size-7 items-center justify-center rounded-md text-fg-subtle transition-colors hover:bg-surface-2 hover:text-fg",
        className,
      )}
    >
      <m.span
        key={done ? "check" : "copy"}
        initial={{ scale: 0.4, opacity: 0, rotate: -30 }}
        animate={{ scale: 1, opacity: 1, rotate: 0 }}
        transition={spring.bouncy}
        className={done ? "text-success" : ""}
      >
        {done ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
      </m.span>
    </button>
  );
}

/* ------------------------------------------------------------------ Tilt-free hover glow wrapper (cursor spotlight) */
export function Spotlight({ children, className }: { children: React.ReactNode; className?: string }) {
  const x = useSpring(useMotionValue(-200), { stiffness: 300, damping: 40 });
  const y = useSpring(useMotionValue(-200), { stiffness: 300, damping: 40 });
  const bg = useTransform([x, y], ([lx, ly]) => `radial-gradient(260px circle at ${lx}px ${ly}px, var(--accent-soft), transparent 70%)`);
  return (
    <div
      className={cn("group relative", className)}
      onPointerMove={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        x.set(e.clientX - r.left);
        y.set(e.clientY - r.top);
      }}
    >
      <m.div
        aria-hidden
        className="pointer-events-none absolute inset-0 rounded-[inherit] opacity-0 transition-opacity duration-300 group-hover:opacity-100"
        style={{ background: bg }}
      />
      {children}
    </div>
  );
}
