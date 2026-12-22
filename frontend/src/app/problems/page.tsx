"use client";

import { AnimatePresence, m } from "framer-motion";
import { CheckCircle2, CircleDashed, Search, Shuffle } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { Button } from "@/components/ui/button";
import { Card, DifficultyBadge, Skeleton, Tag } from "@/components/ui/primitives";
import { Tabs } from "@/components/ui/tabs";
import { useApi } from "@/lib/hooks";
import { fadeUp, stagger } from "@/lib/motion";
import type { Difficulty, ProblemSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

type Filter = "all" | Difficulty;

export default function ProblemsPage() {
  const router = useRouter();
  const { user } = useAuth();
  const { data, loading, error } = useApi<ProblemSummary[]>("/problems");
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  // The topic lives in the URL so it can be linked to and survives a reload.
  const topic = useSearchParams().get("topic");
  const setTopic = (t: string | null) => window.history.replaceState(null, "", t ? `?topic=${t}` : "/problems");

  // One-problem tags stay searchable but would only clutter the topic row.
  const topics = useMemo(() => {
    const count = new Map<string, { solved: number; total: number }>();
    for (const p of data ?? [])
      for (const t of p.tags) {
        const c = count.get(t) ?? { solved: 0, total: 0 };
        count.set(t, { solved: c.solved + (p.solved ? 1 : 0), total: c.total + 1 });
      }
    return [...count].filter(([t, c]) => c.total > 1 || t === topic).sort((a, b) => b[1].total - a[1].total);
  }, [data, topic]);
  const rows = useMemo(
    () =>
      (data ?? [])
        .map((p, i) => ({ ...p, n: i + 1 }))
        .filter(
          (p) =>
            (filter === "all" || p.difficulty === filter) &&
            (!topic || p.tags.includes(topic)) &&
            (!q || `${p.title} ${p.tags.join(" ")}`.toLowerCase().includes(q.trim().toLowerCase())),
        ),
    [data, filter, topic, q],
  );
  const solved = (data ?? []).filter((p) => p.solved).length;
  const tabLabel = (d: Difficulty, name: string) => {
    const of = (data ?? []).filter((p) => p.difficulty === d);
    return (
      <>
        {name}
        {of.length > 0 && (
          <span className="text-fg-subtle font-mono text-[11px] tabular-nums">
            {user ? `${of.filter((p) => p.solved).length}/${of.length}` : of.length}
          </span>
        )}
      </>
    );
  };
  const pickOne = () => {
    const todo = rows.filter((p) => !p.solved);
    const from = todo.length ? todo : rows;
    router.push(`/problems/${from[Math.floor(Math.random() * from.length)].slug}`);
  };

  return (
    <div className="mx-auto max-w-[var(--content-max)] px-4 py-10 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">Targets</h1>
          <p className="text-fg-muted mt-1 text-sm">
            {data ? (
              user ? (
                `${solved} of ${data.length} cleared`
              ) : (
                <>
                  {data.length} targets.{" "}
                  <Link href="/login?next=/problems" className="text-accent hover:underline">
                    Sign in
                  </Link>{" "}
                  to track your progress.
                </>
              )
            ) : (
              "Loading targets"
            )}
          </p>
        </div>
        {user && data && data.length > 0 && (
          <div className="bg-surface-3 h-2 w-56 overflow-hidden rounded-full" aria-hidden>
            <m.div
              className="bg-accent-gradient h-full"
              initial={{ width: 0 }}
              animate={{ width: `${(solved / data.length) * 100}%` }}
              transition={{ duration: 1, ease: [0.16, 1, 0.3, 1] }}
            />
          </div>
        )}
      </div>

      <div className="mt-8 flex flex-wrap items-center gap-3">
        <Tabs<Filter>
          value={filter}
          onChange={setFilter}
          tabs={[
            { value: "all", label: "All" },
            { value: "easy", label: tabLabel("easy", "LVL 1") },
            { value: "medium", label: tabLabel("medium", "LVL 2") },
            { value: "hard", label: tabLabel("hard", "LVL 3") },
          ]}
        />
        <div className="gradient-ring min-w-0 flex-1 rounded-[var(--radius-md)] sm:ml-auto sm:w-72 sm:flex-none">
          <Search className="text-fg-subtle pointer-events-none absolute top-1/2 left-3 z-10 size-4 -translate-y-1/2" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Title or topic"
            aria-label="Find target"
            className="border-border bg-surface h-9 w-full rounded-[var(--radius-md)] border pr-3 pl-9 text-sm outline-none focus:border-transparent"
          />
        </div>
        <Button onClick={pickOne} disabled={!rows.length} title="Open a random unsolved problem from this list">
          <Shuffle /> Random
        </Button>
      </div>
      {topics.length > 0 && (
        <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label="Topics">
          {topics.map(([t, c]) => (
            <button
              key={t}
              onClick={() => setTopic(topic === t ? null : t)}
              aria-pressed={topic === t}
              className={cn(
                "flex h-8 items-center gap-2 rounded-md border px-3 text-[13px] capitalize transition-colors",
                topic === t
                  ? "border-accent/50 bg-accent-soft text-accent"
                  : "border-border text-fg-muted hover:border-border-strong hover:text-fg",
              )}
            >
              {t.replaceAll("-", " ")}
              <span className="text-fg-subtle font-mono text-[11px] tabular-nums">
                {user ? `${c.solved}/${c.total}` : c.total}
              </span>
            </button>
          ))}
        </div>
      )}

      <Card className="mt-6 overflow-hidden">
        <div className="border-border text-fg-subtle grid grid-cols-[32px_1fr_76px] items-center gap-3 border-b px-4 py-3 text-xs sm:grid-cols-[32px_1fr_240px_100px_76px] sm:gap-4 sm:px-5">
          <span />
          <span>Target</span>
          <span className="hidden sm:block">Tags</span>
          <span className="hidden sm:block">Survival</span>
          <span>Level</span>
        </div>
        {error && <p className="text-danger p-6 text-sm">Could not load problems: {error.message}</p>}
        {loading && !data ? (
          <div className="divide-border divide-y">
            {Array.from({ length: 8 }).map((_, i) => (
              <div key={i} className="flex items-center gap-4 px-5 py-4">
                <Skeleton className="size-5 rounded-full" />
                <Skeleton className="h-4 w-1/3" />
                <Skeleton className="ml-auto h-5 w-16 rounded-full" />
              </div>
            ))}
          </div>
        ) : (
          <m.ul variants={stagger(0.025)} initial="hidden" animate="show" className="divide-border divide-y">
            <AnimatePresence initial={false}>
              {rows.map((p) => (
                <m.li key={p.slug} variants={fadeUp} layout exit={{ opacity: 0, height: 0 }}>
                  <Link
                    href={`/problems/${p.slug}`}
                    className="group hover:bg-surface-2 grid grid-cols-[32px_1fr_76px] items-center gap-3 px-4 py-3.5 transition-colors sm:grid-cols-[32px_1fr_240px_100px_76px] sm:gap-4 sm:px-5"
                  >
                    {p.solved ? (
                      <CheckCircle2 className="text-success size-5" aria-label="Solved" />
                    ) : p.attempted ? (
                      <CircleDashed className="text-warning size-5" aria-label="Attempted" />
                    ) : (
                      <span className="text-fg-subtle font-mono text-xs">0x{p.n.toString(16).padStart(2, "0")}</span>
                    )}
                    <span className="truncate font-medium transition-transform duration-200 group-hover:translate-x-0.5">
                      {p.title}
                    </span>
                    <span className="hidden gap-1 overflow-hidden sm:flex">
                      {p.tags.slice(0, 2).map((t) => (
                        <Tag key={t}>{t}</Tag>
                      ))}
                    </span>
                    <span className="text-fg-muted hidden font-mono text-sm sm:block">
                      {p.acceptance != null ? `${p.acceptance}%` : "—"}
                    </span>
                    <DifficultyBadge d={p.difficulty} />
                  </Link>
                </m.li>
              ))}
            </AnimatePresence>
            {rows.length === 0 && data && <li className="text-fg-subtle p-10 text-center text-sm">Nothing matches.</li>}
          </m.ul>
        )}
      </Card>
    </div>
  );
}
