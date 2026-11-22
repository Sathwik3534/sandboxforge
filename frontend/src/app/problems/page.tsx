"use client";

import { AnimatePresence, m } from "framer-motion";
import { CheckCircle2, CircleDashed, Search } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Card, DifficultyBadge, Skeleton, Tag } from "@/components/ui/primitives";
import { Tabs } from "@/components/ui/tabs";
import { useApi } from "@/lib/hooks";
import { fadeUp, stagger } from "@/lib/motion";
import type { Difficulty, ProblemSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

type Filter = "all" | Difficulty;

export default function ProblemsPage() {
  const { data, loading, error } = useApi<ProblemSummary[]>("/problems");
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const [tag, setTag] = useState<string | null>(null);

  const tags = useMemo(() => [...new Set((data ?? []).flatMap((p) => p.tags))].sort(), [data]);
  const rows = useMemo(
    () =>
      (data ?? []).filter(
        (p) =>
          (filter === "all" || p.difficulty === filter) &&
          (!tag || p.tags.includes(tag)) &&
          (!q || p.title.toLowerCase().includes(q.toLowerCase())),
      ),
    [data, filter, tag, q],
  );
  const solved = (data ?? []).filter((p) => p.solved).length;

  return (
    <div className="mx-auto max-w-[var(--content-max)] px-4 py-10 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">Problems</h1>
          <p className="mt-1 text-sm text-fg-muted">
            {data ? (
              <>
                {solved} of {data.length} solved
              </>
            ) : (
              "Loading problem set…"
            )}
          </p>
        </div>
        {data && data.length > 0 && (
          <div className="h-2 w-56 overflow-hidden rounded-full bg-surface-3" aria-hidden>
            <m.div
              className="h-full bg-accent-gradient"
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
            { value: "easy", label: "Easy" },
            { value: "medium", label: "Medium" },
            { value: "hard", label: "Hard" },
          ]}
        />
        <div className="gradient-ring ml-auto w-full rounded-[var(--radius-md)] sm:w-72">
          <Search className="pointer-events-none absolute left-3 top-1/2 z-10 size-4 -translate-y-1/2 text-fg-subtle" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search problems"
            aria-label="Search problems"
            className="h-9 w-full rounded-[var(--radius-md)] border border-border bg-surface pl-9 pr-3 text-sm outline-none focus:border-transparent"
          />
        </div>
      </div>
      {tags.length > 0 && (
        <div className="mt-4 flex flex-wrap gap-1.5">
          {tags.map((t) => (
            <button
              key={t}
              onClick={() => setTag(tag === t ? null : t)}
              aria-pressed={tag === t}
              className={cn(
                "rounded-md border px-2 py-0.5 font-mono text-[11px] transition-colors",
                tag === t ? "border-accent/50 bg-accent-soft text-accent" : "border-border text-fg-subtle hover:text-fg-muted",
              )}
            >
              {t}
            </button>
          ))}
        </div>
      )}

      <Card className="mt-6 overflow-hidden">
        <div className="grid grid-cols-[32px_1fr_100px] items-center gap-4 border-b border-border px-5 py-3 text-xs uppercase tracking-wider text-fg-subtle sm:grid-cols-[32px_1fr_200px_100px_90px]">
          <span />
          <span>Title</span>
          <span className="hidden sm:block">Tags</span>
          <span className="hidden sm:block">Acceptance</span>
          <span>Difficulty</span>
        </div>
        {error && <p className="p-6 text-sm text-danger">Could not load problems: {error.message}</p>}
        {loading && !data ? (
          <div className="divide-y divide-border">
            {Array.from({ length: 8 }).map((_, i) => (
              <div key={i} className="flex items-center gap-4 px-5 py-4">
                <Skeleton className="size-5 rounded-full" />
                <Skeleton className="h-4 w-1/3" />
                <Skeleton className="ml-auto h-5 w-16 rounded-full" />
              </div>
            ))}
          </div>
        ) : (
          <m.ul variants={stagger(0.025)} initial="hidden" animate="show" className="divide-y divide-border">
            <AnimatePresence initial={false}>
              {rows.map((p, i) => (
                <m.li key={p.slug} variants={fadeUp} layout exit={{ opacity: 0, height: 0 }}>
                  <Link
                    href={`/problems/${p.slug}`}
                    className="group grid grid-cols-[32px_1fr_100px] items-center gap-4 px-5 py-3.5 transition-colors hover:bg-surface-2 sm:grid-cols-[32px_1fr_200px_100px_90px]"
                  >
                    {p.solved ? (
                      <CheckCircle2 className="size-5 text-success" aria-label="Solved" />
                    ) : p.attempted ? (
                      <CircleDashed className="size-5 text-warning" aria-label="Attempted" />
                    ) : (
                      <span className="font-mono text-xs text-fg-subtle">{i + 1}</span>
                    )}
                    <span className="truncate font-medium transition-transform duration-200 group-hover:translate-x-0.5">
                      {p.title}
                    </span>
                    <span className="hidden gap-1 overflow-hidden sm:flex">
                      {p.tags.slice(0, 2).map((t) => (
                        <Tag key={t}>{t}</Tag>
                      ))}
                    </span>
                    <span className="hidden font-mono text-sm text-fg-muted sm:block">
                      {p.acceptance != null ? `${p.acceptance}%` : "—"}
                    </span>
                    <DifficultyBadge d={p.difficulty} />
                  </Link>
                </m.li>
              ))}
            </AnimatePresence>
            {rows.length === 0 && data && <li className="p-10 text-center text-sm text-fg-subtle">No problems match.</li>}
          </m.ul>
        )}
      </Card>
    </div>
  );
}
