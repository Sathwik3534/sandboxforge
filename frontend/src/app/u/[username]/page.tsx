"use client";

import { m } from "framer-motion";
import { CalendarDays, Target, Trophy } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Heatmap } from "@/components/profile/heatmap";
import { Card, NumberTicker, Skeleton, VerdictBadge } from "@/components/ui/primitives";
import { useApi } from "@/lib/hooks";
import { fadeUp, stagger } from "@/lib/motion";
import type { Profile } from "@/lib/types";
import { formatMs, timeAgo } from "@/lib/utils";

export default function ProfilePage() {
  const { username } = useParams<{ username: string }>();
  const { data: p, error } = useApi<Profile>(`/users/${encodeURIComponent(username)}`);

  if (error) return <p className="py-24 text-center text-fg-muted">User not found.</p>;
  if (!p)
    return (
      <div className="mx-auto max-w-[1000px] space-y-4 px-4 py-10">
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-40 w-full" />
      </div>
    );

  const diffTotal = p.by_difficulty.easy + p.by_difficulty.medium + p.by_difficulty.hard;
  return (
    <m.div variants={stagger(0.06)} initial="hidden" animate="show" className="mx-auto max-w-[1000px] space-y-5 px-4 py-10 sm:px-6">
      <m.div variants={fadeUp} className="flex items-center gap-4">
        <div className="grid size-16 place-items-center rounded-2xl bg-accent-gradient text-2xl font-semibold uppercase text-white shadow-[var(--glow)]">
          {p.username[0]}
        </div>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{p.username}</h1>
          <p className="flex items-center gap-1.5 text-sm text-fg-muted">
            <CalendarDays className="size-3.5" /> joined {new Date(p.joined).toLocaleDateString(undefined, { month: "long", year: "numeric" })}
            {p.rank && (
              <>
                {" · "}
                <Trophy className="size-3.5" /> rank #{p.rank}
              </>
            )}
          </p>
        </div>
      </m.div>

      <m.div variants={fadeUp} className="grid gap-3 sm:grid-cols-3">
        {[
          { label: "Solved", value: p.solved, suffix: "" },
          { label: "Submissions", value: p.submissions, suffix: "" },
          { label: "Acceptance", value: p.acceptance, suffix: "%", decimals: 1 },
        ].map((s) => (
          <Card key={s.label} className="p-5">
            <div className="text-xs uppercase tracking-wider text-fg-subtle">{s.label}</div>
            <div className="mt-1 text-3xl font-semibold">
              <NumberTicker value={s.value} suffix={s.suffix} decimals={s.decimals ?? 0} />
            </div>
          </Card>
        ))}
      </m.div>

      <m.div variants={fadeUp}>
        <Card className="p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-medium">Activity</h2>
            <span className="text-xs text-fg-subtle">last 12 months</span>
          </div>
          <Heatmap days={p.heatmap} />
        </Card>
      </m.div>

      <div className="grid gap-5 md:grid-cols-[1fr_1.6fr]">
        <m.div variants={fadeUp}>
          <Card className="h-full p-5">
            <h2 className="mb-4 flex items-center gap-2 font-medium">
              <Target className="size-4 text-accent" /> Solved by difficulty
            </h2>
            {(["easy", "medium", "hard"] as const).map((d) => (
              <div key={d} className="mb-3">
                <div className="mb-1 flex justify-between text-sm">
                  <span className="capitalize text-fg-muted">{d}</span>
                  <span className="font-mono">{p.by_difficulty[d]}</span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-surface-3">
                  <m.div
                    className="h-full rounded-full"
                    style={{ background: `var(--${d})` }}
                    initial={{ width: 0 }}
                    animate={{ width: diffTotal ? `${(p.by_difficulty[d] / diffTotal) * 100}%` : 0 }}
                    transition={{ duration: 0.9, ease: [0.16, 1, 0.3, 1], delay: 0.2 }}
                  />
                </div>
              </div>
            ))}
            <h3 className="mb-2 mt-6 text-sm font-medium text-fg-muted">Languages</h3>
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(p.languages).map(([l, n]) => (
                <span key={l} className="rounded-md border border-border bg-surface px-2 py-0.5 font-mono text-[11px] text-fg-muted">
                  {l} · {n}
                </span>
              ))}
            </div>
          </Card>
        </m.div>
        <m.div variants={fadeUp}>
          <Card className="h-full overflow-hidden">
            <h2 className="border-b border-border px-5 py-4 font-medium">Recent submissions</h2>
            <ul className="divide-y divide-border">
              {p.recent.map((s) => (
                <li key={s.id} className="flex items-center gap-3 px-5 py-3 text-sm">
                  <Link href={`/problems/${s.problem_slug}`} className="min-w-0 flex-1 truncate hover:text-accent">
                    {s.problem_title}
                  </Link>
                  <VerdictBadge v={s.verdict} short />
                  <span className="hidden w-14 text-right font-mono text-xs text-fg-subtle sm:block">{formatMs(s.time_ms)}</span>
                  <span className="w-16 text-right text-xs text-fg-subtle">{timeAgo(s.created_at)}</span>
                </li>
              ))}
              {!p.recent.length && <li className="px-5 py-8 text-center text-sm text-fg-subtle">No submissions yet.</li>}
            </ul>
          </Card>
        </m.div>
      </div>
    </m.div>
  );
}
