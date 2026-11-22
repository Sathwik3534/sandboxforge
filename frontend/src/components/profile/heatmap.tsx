"use client";

import { m } from "framer-motion";
import { useMemo, useState } from "react";

const DAY = 86_400_000;
const LEVEL_VARS = ["var(--heat-0)", "var(--heat-1)", "var(--heat-2)", "var(--heat-3)", "var(--heat-4)"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** GitHub-style 53-week contribution heatmap of submissions. */
export function Heatmap({ days }: { days: { date: string; count: number }[] }) {
  const [hover, setHover] = useState<{ date: string; count: number; x: number; y: number } | null>(null);
  const { weeks, max, monthLabels, total } = useMemo(() => {
    const counts = new Map(days.map((d) => [d.date, d.count]));
    const today = new Date();
    today.setUTCHours(0, 0, 0, 0);
    // start on the Sunday 52 weeks back so columns are whole weeks
    const start = new Date(today.getTime() - 364 * DAY);
    start.setUTCDate(start.getUTCDate() - start.getUTCDay());
    const weeks: { date: string; count: number; future: boolean }[][] = [];
    const monthLabels: { col: number; label: string }[] = [];
    let max = 0;
    let total = 0;
    for (let w = 0; w < 53; w++) {
      const col = [];
      for (let d = 0; d < 7; d++) {
        const t = new Date(start.getTime() + (w * 7 + d) * DAY);
        const iso = t.toISOString().slice(0, 10);
        const c = counts.get(iso) ?? 0;
        max = Math.max(max, c);
        total += c;
        col.push({ date: iso, count: c, future: t > today });
        if (t.getUTCDate() === 1) monthLabels.push({ col: w, label: MONTHS[t.getUTCMonth()] });
      }
      weeks.push(col);
    }
    return { weeks, max, monthLabels, total };
  }, [days]);

  const level = (c: number) => (c === 0 ? 0 : Math.min(4, Math.ceil((c / Math.max(1, max)) * 4)));
  const cell = 11;
  const gap = 3;

  return (
    <div className="relative">
      <div className="overflow-x-auto pb-2">
        <svg
          width={53 * (cell + gap) + 24}
          height={7 * (cell + gap) + 18}
          role="img"
          aria-label={`${total} submissions in the last year`}
        >
          {monthLabels.map((m) => (
            <text key={`${m.col}-${m.label}`} x={24 + m.col * (cell + gap)} y={9} className="fill-[var(--fg-subtle)] text-[9px]">
              {m.label}
            </text>
          ))}
          {["Mon", "Wed", "Fri"].map((d, i) => (
            <text key={d} x={0} y={18 + (i * 2 + 1) * (cell + gap) + 9} className="fill-[var(--fg-subtle)] text-[9px]">
              {d}
            </text>
          ))}
          {weeks.map((col, w) =>
            col.map((d, i) =>
              d.future ? null : (
                <m.rect
                  key={d.date}
                  x={24 + w * (cell + gap)}
                  y={16 + i * (cell + gap)}
                  width={cell}
                  height={cell}
                  rx={2.5}
                  fill={LEVEL_VARS[level(d.count)]}
                  initial={{ opacity: 0, scale: 0.4 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ delay: w * 0.012 + i * 0.004, duration: 0.25 }}
                  style={{ transformOrigin: "center", transformBox: "fill-box" }}
                  onPointerEnter={(e) => setHover({ ...d, x: e.clientX, y: e.clientY })}
                  onPointerLeave={() => setHover(null)}
                />
              ),
            ),
          )}
        </svg>
      </div>
      <div className="mt-2 flex items-center justify-end gap-1.5 text-[11px] text-fg-subtle">
        Less
        {LEVEL_VARS.map((c) => (
          <span key={c} className="size-[11px] rounded-[2.5px]" style={{ background: c }} />
        ))}
        More
      </div>
      {hover && (
        <div
          className="glass pointer-events-none fixed z-50 -translate-x-1/2 -translate-y-[calc(100%+10px)] rounded-lg bg-bg-elevated px-2.5 py-1.5 text-xs shadow-md"
          style={{ left: hover.x, top: hover.y }}
        >
          <span className="font-semibold">{hover.count} submission{hover.count === 1 ? "" : "s"}</span>{" "}
          <span className="text-fg-subtle">on {new Date(hover.date + "T00:00:00Z").toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" })}</span>
        </div>
      )}
    </div>
  );
}
