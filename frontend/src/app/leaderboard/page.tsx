"use client";

import { AnimatePresence, m } from "framer-motion";
import { Crown, Medal, Trophy } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef } from "react";
import { useAuth } from "@/components/auth-provider";
import { Card, NumberTicker, Skeleton } from "@/components/ui/primitives";
import { useApi } from "@/lib/hooks";
import { spring } from "@/lib/motion";
import type { LeaderboardRow } from "@/lib/types";
import { cn } from "@/lib/utils";

const PODIUM = [
  { icon: Crown, ring: "from-[#fde68a] to-[#f59e0b]", label: "1st" },
  { icon: Medal, ring: "from-[#e5e7eb] to-[#9ca3af]", label: "2nd" },
  { icon: Medal, ring: "from-[#fdba74] to-[#c2410c]", label: "3rd" },
];

export default function LeaderboardPage() {
  const { user } = useAuth();
  const { data, loading, reload } = useApi<LeaderboardRow[]>("/leaderboard?limit=100");
  const prev = useRef<Map<string, number>>(new Map());

  // Poll so rank changes animate in live (layout animations move rows).
  useEffect(() => {
    const t = window.setInterval(() => void reload(), 10_000);
    return () => window.clearInterval(t);
  }, [reload]);

  const moved = (row: LeaderboardRow) => {
    const before = prev.current.get(row.username);
    return before == null ? 0 : before - row.rank;
  };
  useEffect(() => {
    if (data) prev.current = new Map(data.map((r) => [r.username, r.rank]));
  }, [data]);

  return (
    <div className="mx-auto max-w-[900px] px-4 py-10 sm:px-6">
      <div className="flex items-center gap-3">
        <div className="grid size-11 place-items-center rounded-2xl bg-accent-gradient shadow-[var(--glow)]">
          <Trophy className="size-5 text-white" />
        </div>
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">Leaderboard</h1>
          <p className="text-sm text-fg-muted">Ranked by problems solved, then penalty (20 per wrong attempt before AC).</p>
        </div>
      </div>

      {data && data.length >= 3 && (
        <div className="mt-10 grid grid-cols-3 items-end gap-3">
          {[1, 0, 2].map((i, col) => {
            const r = data[i];
            const P = PODIUM[i];
            return (
              <m.div
                key={r.username}
                initial={{ opacity: 0, y: 30 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ ...spring.soft, delay: 0.1 + col * 0.08 }}
              >
                <Card className={cn("flex flex-col items-center px-3 pb-5 text-center", i === 0 ? "pt-8" : "pt-5")}>
                  <div className={cn("rounded-full bg-gradient-to-br p-[2px]", P.ring)}>
                    <div className="grid size-14 place-items-center rounded-full bg-bg-elevated text-lg font-semibold uppercase">
                      {r.username[0]}
                    </div>
                  </div>
                  <P.icon className={cn("mt-3 size-4", i === 0 ? "text-[#f59e0b]" : "text-fg-subtle")} />
                  <Link href={`/u/${r.username}`} className="mt-1 max-w-full truncate font-medium hover:text-accent">
                    {r.username}
                  </Link>
                  <div className="text-gradient text-2xl font-semibold">
                    <NumberTicker value={r.solved} />
                  </div>
                  <div className="text-xs text-fg-subtle">solved · {r.penalty} pen</div>
                </Card>
              </m.div>
            );
          })}
        </div>
      )}

      <Card className="mt-6 overflow-hidden">
        <div className="grid grid-cols-[64px_1fr_90px_90px] border-b border-border px-5 py-3 text-xs uppercase tracking-wider text-fg-subtle">
          <span>Rank</span>
          <span>User</span>
          <span className="text-right">Solved</span>
          <span className="text-right">Penalty</span>
        </div>
        {loading && !data ? (
          <div className="space-y-3 p-5">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-6" />
            ))}
          </div>
        ) : data?.length ? (
          <ul>
            <AnimatePresence initial={false}>
              {data.map((r, i) => {
                const delta = moved(r);
                const me = user?.username === r.username;
                return (
                  <m.li
                    key={r.username}
                    layout
                    transition={spring.soft}
                    initial={{ opacity: 0, x: -8 }}
                    animate={{ opacity: 1, x: 0, transition: { delay: Math.min(i, 20) * 0.02 } }}
                    className={cn(
                      "grid grid-cols-[64px_1fr_90px_90px] items-center border-b border-border px-5 py-3 last:border-0",
                      me && "bg-accent-soft",
                    )}
                  >
                    <span className="flex items-center gap-1.5 font-mono text-sm">
                      {r.rank}
                      {delta !== 0 && (
                        <m.span
                          initial={{ opacity: 0, y: delta > 0 ? 6 : -6 }}
                          animate={{ opacity: 1, y: 0 }}
                          className={cn("text-[10px]", delta > 0 ? "text-success" : "text-danger")}
                        >
                          {delta > 0 ? `▲${delta}` : `▼${-delta}`}
                        </m.span>
                      )}
                    </span>
                    <Link href={`/u/${r.username}`} className="truncate font-medium hover:text-accent">
                      {r.username} {me && <span className="text-xs text-accent">(you)</span>}
                    </Link>
                    <span className="text-right font-mono">{r.solved}</span>
                    <span className="text-right font-mono text-fg-muted">{r.penalty}</span>
                  </m.li>
                );
              })}
            </AnimatePresence>
          </ul>
        ) : (
          <p className="p-10 text-center text-sm text-fg-subtle">Nobody has solved anything yet. Be the first!</p>
        )}
      </Card>
    </div>
  );
}
