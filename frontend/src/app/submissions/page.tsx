"use client";

import { m } from "framer-motion";
import Link from "next/link";
import { useAuth } from "@/components/auth-provider";
import { Card, Skeleton, VerdictBadge } from "@/components/ui/primitives";
import { useApi } from "@/lib/hooks";
import { fadeUp, stagger } from "@/lib/motion";
import type { SubmissionListItem } from "@/lib/types";
import { formatBytesKB, formatMs, timeAgo } from "@/lib/utils";

export default function SubmissionsPage() {
  const { user, loading: authLoading } = useAuth();
  const { data, loading } = useApi<SubmissionListItem[]>(user ? "/submissions?kind=all&limit=100" : null);

  if (!authLoading && !user)
    return (
      <p className="py-24 text-center text-fg-muted">
        <Link href="/login?next=/submissions" className="text-accent">
          Sign in
        </Link>{" "}
        to see your submissions.
      </p>
    );

  return (
    <div className="mx-auto max-w-[1000px] px-4 py-10 sm:px-6">
      <h1 className="text-3xl font-semibold tracking-tight">My submissions</h1>
      <Card className="mt-6 overflow-hidden">
        <div className="grid grid-cols-[1fr_130px_70px] gap-3 border-b border-border px-5 py-3 text-xs uppercase tracking-wider text-fg-subtle sm:grid-cols-[1fr_170px_80px_80px_80px_90px]">
          <span>Problem</span>
          <span>Verdict</span>
          <span className="hidden sm:block">Lang</span>
          <span className="hidden text-right sm:block">Time</span>
          <span className="hidden text-right sm:block">Memory</span>
          <span className="text-right">When</span>
        </div>
        {loading || !data ? (
          <div className="space-y-3 p-5">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-6" />
            ))}
          </div>
        ) : (
          <m.ul variants={stagger(0.02)} initial="hidden" animate="show" className="divide-y divide-border">
            {data.map((s) => (
              <m.li
                key={s.id}
                variants={fadeUp}
                className="grid grid-cols-[1fr_130px_70px] items-center gap-3 px-5 py-3 text-sm sm:grid-cols-[1fr_170px_80px_80px_80px_90px]"
              >
                <Link href={`/problems/${s.problem_slug}`} className="truncate hover:text-accent">
                  {s.problem_title}
                  {s.kind === "run" && <span className="ml-2 text-xs text-fg-subtle">(sample run)</span>}
                </Link>
                <VerdictBadge v={s.verdict} />
                <span className="hidden font-mono text-xs text-fg-muted sm:block">{s.language}</span>
                <span className="hidden text-right font-mono text-xs sm:block">{formatMs(s.time_ms)}</span>
                <span className="hidden text-right font-mono text-xs sm:block">{formatBytesKB(s.memory_kb)}</span>
                <span className="text-right text-xs text-fg-subtle">{timeAgo(s.created_at)}</span>
              </m.li>
            ))}
            {!data.length && <li className="p-10 text-center text-sm text-fg-subtle">Nothing here yet.</li>}
          </m.ul>
        )}
      </Card>
    </div>
  );
}
