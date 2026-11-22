"use client";

import { m } from "framer-motion";
import { Activity, FileClock, ListChecks, Plus, RefreshCw, Shield, Wrench } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { useAuth } from "@/components/auth-provider";
import { Button } from "@/components/ui/button";
import { Card, DifficultyBadge, Input, NumberTicker, Skeleton } from "@/components/ui/primitives";
import { Tabs } from "@/components/ui/tabs";
import { api, ApiError } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { fadeUp, stagger } from "@/lib/motion";
import type { Difficulty } from "@/lib/types";
import { timeAgo } from "@/lib/utils";

type Tab = "problems" | "queue" | "audit" | "tools";

interface AdminProblemRow {
  id: number;
  slug: string;
  title: string;
  difficulty: Difficulty;
  is_published: boolean;
  tests: number;
  samples: number;
}
interface QueueInfo {
  depth: Record<string, number>;
  dead_letters: Record<string, string>[];
}
interface AuditRow {
  id: number;
  actor_id: string | null;
  action: string;
  target: string;
  details: Record<string, unknown>;
  ip: string | null;
  created_at: string;
}

export default function AdminPage() {
  const { user, loading } = useAuth();
  const [tab, setTab] = useState<Tab>("problems");
  const isAdmin = user?.role === "admin";
  const problems = useApi<AdminProblemRow[]>(isAdmin ? "/admin/problems" : null);
  const queue = useApi<QueueInfo>(isAdmin && tab === "queue" ? "/admin/queue" : null);
  const audit = useApi<AuditRow[]>(isAdmin && tab === "audit" ? "/admin/audit" : null);

  if (loading) return <Skeleton className="mx-auto mt-16 h-40 max-w-4xl" />;
  if (!isAdmin)
    return (
      <div className="py-24 text-center">
        <Shield className="mx-auto size-8 text-fg-subtle" />
        <p className="mt-3 text-fg-muted">Admins only.</p>
      </div>
    );

  return (
    <div className="mx-auto max-w-[1100px] px-4 py-10 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="flex items-center gap-2 text-3xl font-semibold tracking-tight">
          <Shield className="size-6 text-accent" /> Admin
        </h1>
        <Button asChild variant="primary">
          <Link href="/admin/problems/new">
            <Plus /> New problem
          </Link>
        </Button>
      </div>
      <Tabs<Tab>
        className="mt-6"
        value={tab}
        onChange={setTab}
        tabs={[
          { value: "problems", label: <><ListChecks className="size-4" /> Problems</> },
          { value: "queue", label: <><Activity className="size-4" /> Queue</> },
          { value: "audit", label: <><FileClock className="size-4" /> Audit log</> },
          { value: "tools", label: <><Wrench className="size-4" /> Tools</> },
        ]}
      />

      <m.div key={tab} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="mt-6">
        {tab === "problems" && (
          <Card className="overflow-hidden">
            {!problems.data ? (
              <Skeleton className="m-5 h-24" />
            ) : (
              <m.ul variants={stagger(0.02)} initial="hidden" animate="show" className="divide-y divide-border">
                {problems.data.map((p) => (
                  <m.li key={p.id} variants={fadeUp}>
                    <Link href={`/admin/problems/${p.id}`} className="flex items-center gap-3 px-5 py-3 text-sm hover:bg-surface-2">
                      <span className="w-8 font-mono text-xs text-fg-subtle">#{p.id}</span>
                      <span className="flex-1 truncate font-medium">{p.title}</span>
                      <span className="hidden font-mono text-xs text-fg-subtle sm:block">
                        {p.tests} tests · {p.samples} samples
                      </span>
                      {!p.is_published && <span className="text-xs text-warning">draft</span>}
                      <DifficultyBadge d={p.difficulty} />
                    </Link>
                  </m.li>
                ))}
              </m.ul>
            )}
          </Card>
        )}

        {tab === "queue" && (
          <div className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3">
              {Object.entries(queue.data?.depth ?? { playground: 0, submit: 0, delayed: 0 }).map(([k, v]) => (
                <Card key={k} className="p-5">
                  <div className="text-xs uppercase tracking-wider text-fg-subtle">{k} lane</div>
                  <div className="mt-1 text-3xl font-semibold">
                    <NumberTicker value={v} />
                  </div>
                </Card>
              ))}
            </div>
            <Card className="p-5">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="font-medium">Dead letters (latest 20)</h2>
                <Button size="sm" variant="ghost" onClick={() => void queue.reload()}>
                  <RefreshCw /> Refresh
                </Button>
              </div>
              {queue.data?.dead_letters.length ? (
                <ul className="space-y-2 font-mono text-xs">
                  {queue.data.dead_letters.map((d) => (
                    <li key={d.id} className="rounded-lg border border-border bg-surface px-3 py-2">
                      <span className="text-fg">{d.job_id ?? "?"}</span> <span className="text-fg-subtle">{d.kind}</span>{" "}
                      <span className="text-danger">{d.reason}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-fg-subtle">No dead letters. 🎉</p>
              )}
            </Card>
          </div>
        )}

        {tab === "audit" && (
          <Card className="overflow-hidden">
            <ul className="divide-y divide-border font-mono text-xs">
              {(audit.data ?? []).map((a) => (
                <li key={a.id} className="grid grid-cols-[150px_1fr_110px] gap-3 px-5 py-2.5">
                  <span className="text-accent">{a.action}</span>
                  <span className="truncate text-fg-muted">
                    {a.target} {JSON.stringify(a.details)}
                  </span>
                  <span className="text-right text-fg-subtle">{timeAgo(a.created_at)}</span>
                </li>
              ))}
              {audit.data && !audit.data.length && <li className="p-8 text-center text-fg-subtle">No admin actions yet.</li>}
            </ul>
          </Card>
        )}

        {tab === "tools" && <Tools />}
      </m.div>
    </div>
  );
}

function Tools() {
  const [sid, setSid] = useState("");
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card className="p-5">
        <h2 className="font-medium">Re-run a submission</h2>
        <p className="mt-1 text-sm text-fg-muted">Re-queues judging (e.g. after fixing test data). Audited.</p>
        <form
          className="mt-4 flex gap-2"
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              await api(`/admin/submissions/${sid.trim()}/rerun`, { method: "POST" });
              toast.success("Re-queued");
            } catch (err) {
              toast.error((err as ApiError).message);
            }
          }}
        >
          <div className="flex-1">
            <Input id="sid" placeholder="submission id (uuid)" value={sid} onChange={(e) => setSid(e.target.value)} />
          </div>
          <Button type="submit" variant="primary" className="h-10">
            Rerun
          </Button>
        </form>
      </Card>
      <Card className="p-5">
        <h2 className="font-medium">Rebuild leaderboard cache</h2>
        <p className="mt-1 text-sm text-fg-muted">Recomputes every user&apos;s solved/penalty into Redis.</p>
        <Button
          className="mt-4"
          onClick={async () => {
            const r = await api<{ users: number }>("/admin/leaderboard/rebuild", { method: "POST" });
            toast.success(`Rebuilt for ${r.users} users`);
          }}
        >
          <RefreshCw /> Rebuild
        </Button>
      </Card>
    </div>
  );
}
