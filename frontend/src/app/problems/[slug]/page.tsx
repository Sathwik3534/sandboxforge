"use client";

import { m } from "framer-motion";
import { CheckCircle2, ChevronLeft, ChevronRight, Clock, Cpu, FlaskConical, Keyboard, List, Loader2, Play, RotateCcw, Send } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { useAuth } from "@/components/auth-provider";
import { CodeEditor } from "@/components/problem/code-editor";
import { LanguageSelect } from "@/components/problem/language-select";
import { Markdown } from "@/components/problem/markdown";
import { VerdictPanel } from "@/components/problem/verdict-panel";
import { Button } from "@/components/ui/button";
import { CopyButton, DifficultyBadge, Skeleton, Tag, VerdictBadge } from "@/components/ui/primitives";
import { ResizableGroup, ResizablePanel, ResizeHandle } from "@/components/ui/resizable";
import { Tabs } from "@/components/ui/tabs";
import { api, ApiError } from "@/lib/api";
import { useApi, useJudgeStream, useLocalStorage } from "@/lib/hooks";
import type { Language, ProblemDetail, ProblemSummary, Submission, SubmissionListItem } from "@/lib/types";
import { cn, formatBytesKB, formatMs, timeAgo } from "@/lib/utils";

function useIsWide() {
  const [wide, setWide] = useState(true);
  useEffect(() => {
    const mq = window.matchMedia("(min-width: 1024px)");
    const on = () => setWide(mq.matches);
    on();
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return wide;
}

export default function ProblemPage() {
  const { slug } = useParams<{ slug: string }>();
  const router = useRouter();
  const { user } = useAuth();
  const wide = useIsWide();
  const problem = useApi<ProblemDetail>(`/problems/${slug}`);
  const all = useApi<ProblemSummary[]>("/problems").data ?? [];
  const pos = all.findIndex((x) => x.slug === slug);
  const languages = useApi<Language[]>("/languages");
  const [lang, setLang] = useLocalStorage("sf:lang", "python");
  const [vim, setVim] = useLocalStorage("sf:vim", false);
  const [codes, setCodes] = useLocalStorage<Record<string, string>>(`sf:code:${slug}`, {});
  const [leftTab, setLeftTab] = useState<"desc" | "subs">("desc");
  const [bottomTab, setBottomTab] = useState<"tests" | "result">("tests");
  const [job, setJob] = useState<{ id: string; kind: "submit" | "run" } | null>(null);
  const [busy, setBusy] = useState<"run" | "submit" | null>(null);
  const stream = useJudgeStream("submissions", job?.id ?? null);
  const history = useApi<SubmissionListItem[]>(user ? `/submissions?problem=${slug}&kind=submit` : null);

  const p = problem.data;
  const starter = p?.starter_code[lang] ?? "";
  const code = codes[lang] ?? starter;
  const monacoLang = useMemo(() => languages.data?.find((l) => l.key === lang)?.monaco ?? lang, [languages.data, lang]);

  useEffect(() => {
    if (stream.phase === "done" || stream.phase === "error") {
      setBusy(null);
      if (job?.kind === "submit") void history.reload();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stream.phase]);

  const send = useCallback(
    async (kind: "submit" | "run") => {
      if (!user) {
        router.push(`/login?next=/problems/${slug}`);
        return;
      }
      if (busy) return;
      setBusy(kind);
      setBottomTab("result");
      try {
        const sub = await api<Submission>("/submissions", {
          method: "POST",
          body: { problem_slug: slug, language: lang, source: code, kind, idempotency_key: crypto.randomUUID().replace(/-/g, "") },
        });
        setJob({ id: sub.id, kind });
      } catch (e) {
        setBusy(null);
        const err = e as ApiError;
        toast.error(err.status === 409 ? "Same code was just submitted" : "Could not submit", { description: err.message });
      }
    },
    [user, busy, slug, lang, code, router],
  );

  if (problem.error) {
    return (
      <div className="mx-auto max-w-lg px-6 py-24 text-center">
        <h1 className="text-2xl font-semibold">Problem not found</h1>
        <Link href="/problems" className="mt-4 inline-block text-accent">
          Back to problems
        </Link>
      </div>
    );
  }

  const statement = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2 border-b border-border px-3 pt-2 pb-[5px]">
        <Button asChild variant="ghost" size="icon" className="size-8">
          <Link href="/problems" aria-label="Back to problems">
            <List />
          </Link>
        </Button>
        <Tabs
          size="sm"
          value={leftTab}
          onChange={setLeftTab}
          tabs={[
            { value: "desc", label: "Brief" },
            { value: "subs", label: "Log" },
          ]}
        />
        {pos >= 0 && (
          <nav aria-label="Problem order" className="ml-auto flex items-center">
            <StepLink to={all[pos - 1]} label="Previous target" icon={<ChevronLeft />} />
            <StepLink to={all[pos + 1]} label="Next target" icon={<ChevronRight />} />
          </nav>
        )}
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5">
        {leftTab === "desc" ? (
          !p ? (
            <div className="space-y-3">
              <Skeleton className="h-7 w-2/3" />
              <Skeleton className="h-5 w-24" />
              {Array.from({ length: 6 }).map((_, i) => (
                <Skeleton key={i} className="h-4 w-full" />
              ))}
            </div>
          ) : (
            <m.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}>
              <h1 className="text-2xl font-semibold tracking-tight">{p.title}</h1>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <DifficultyBadge d={p.difficulty} />
                {p.solved && (
                  <span className="inline-flex items-center gap-1 text-xs text-success">
                    <CheckCircle2 className="size-3.5" /> Solved
                  </span>
                )}
                <span className="inline-flex items-center gap-1 text-xs text-fg-subtle">
                  <Clock className="size-3.5" /> {p.time_limit_ms} ms
                </span>
                <span className="inline-flex items-center gap-1 text-xs text-fg-subtle">
                  <Cpu className="size-3.5" /> {p.memory_limit_mb} MB
                </span>
                {p.acceptance != null && <span className="text-xs text-fg-subtle">{p.acceptance}% survival</span>}
              </div>
              <div className="mt-5">
                <Markdown>{p.statement_md}</Markdown>
              </div>
              {p.samples.map((s, i) => (
                <div key={i} className="mt-6">
                  <h3 className="mb-2 text-sm font-semibold">Example {i + 1}</h3>
                  <div className="grid gap-2 rounded-xl border border-border bg-surface p-3">
                    <SampleBlock label="Input" text={s.input} />
                    <SampleBlock label="Output" text={s.expected} />
                    {s.explanation && (
                      <p className="text-[13px] text-fg-muted">
                        <span className="font-medium text-fg">Explanation: </span>
                        {s.explanation}
                      </p>
                    )}
                  </div>
                </div>
              ))}
              <div className="mt-6 flex flex-wrap gap-1.5">
                {p.tags.map((t) => (
                  <Link key={t} href={`/problems?topic=${t}`} className="rounded-md hover:opacity-80">
                    <Tag>{t}</Tag>
                  </Link>
                ))}
              </div>
            </m.div>
          )
        ) : (
          <SubmissionHistory items={history.data} loading={history.loading} signedIn={!!user} />
        )}
      </div>
    </div>
  );

  const editor = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2 border-b border-border px-3 py-2">
        {languages.data ? (
          <LanguageSelect languages={languages.data} value={lang} onChange={setLang} />
        ) : (
          <Skeleton className="h-8 w-32" />
        )}
        <Button
          variant="ghost"
          size="sm"
          onClick={() => setVim(!vim)}
          aria-pressed={vim}
          className={cn("max-sm:hidden", vim && "text-accent")}
          title="Toggle Vim keybindings"
        >
          <Keyboard /> Vim
        </Button>
        <Button
          variant="ghost"
          size="sm"
          title="Reset to starter code"
          aria-label="Reset to starter code"
          className="max-sm:hidden"
          onClick={() => setCodes((c) => Object.fromEntries(Object.entries(c).filter(([k]) => k !== lang)))}
        >
          <RotateCcw />
        </Button>
        <div className="ml-auto flex items-center gap-2">
          <Button size="sm" variant="secondary" onClick={() => send("run")} disabled={!!busy || !p} data-testid="run">
            {busy === "run" ? <Loader2 className="animate-spin" /> : <Play />} <span className="max-sm:sr-only">Dry run</span>
          </Button>
          <Button size="sm" variant="primary" onClick={() => send("submit")} disabled={!!busy || !p} data-testid="submit">
            {busy === "submit" ? <Loader2 className="animate-spin" /> : <Send />} Execute
          </Button>
        </div>
      </div>
      <div className="gradient-ring min-h-0 flex-1" data-active={busy ? "true" : undefined}>
        <CodeEditor
          value={code}
          onChange={(v) => setCodes((c) => ({ ...c, [lang]: v }))}
          language={monacoLang}
          vim={vim}
          onRun={() => send("run")}
          onSubmit={() => send("submit")}
        />
      </div>
    </div>
  );

  const output = (
    <div className="flex h-full flex-col">
      <div className="border-b border-border px-3 pt-2 pb-[5px]">
        <Tabs
          size="sm"
          value={bottomTab}
          onChange={setBottomTab}
          tabs={[
            { value: "tests", label: <><FlaskConical className="size-3.5" /> Cases</> },
            {
              value: "result",
              label: (
                <>
                  Result
                  {stream.phase !== "idle" && stream.phase !== "done" && stream.phase !== "error" && (
                    <span className="size-1.5 animate-pulse rounded-full bg-accent" />
                  )}
                </>
              ),
            },
          ]}
        />
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {bottomTab === "tests" ? (
          <div className="space-y-4 p-5">
            {p?.samples.map((s, i) => (
              <div key={i} className="grid gap-2">
                <div className="text-xs font-medium text-fg-muted">Case {i + 1}</div>
                <SampleBlock label="Input" text={s.input} />
                <SampleBlock label="Expected" text={s.expected} />
              </div>
            ))}
          </div>
        ) : (
          <VerdictPanel
            state={stream}
            submissionId={job?.id ?? null}
            kind={job?.kind ?? "submit"}
            timeLimitMs={p?.time_limit_ms ?? 1000}
            memoryLimitMb={p?.memory_limit_mb ?? 256}
            samples={p?.samples ?? []}
          />
        )}
      </div>
    </div>
  );

  return (
    <div className="h-[calc(100dvh-var(--nav-h))] p-2">
      <ResizableGroup orientation={wide ? "horizontal" : "vertical"} className="h-full">
        <ResizablePanel defaultSize="42" minSize="22" className="glass overflow-hidden rounded-[var(--radius-lg)]">
          {statement}
        </ResizablePanel>
        <ResizeHandle orientation={wide ? "horizontal" : "vertical"} />
        <ResizablePanel defaultSize="58" minSize="30">
          <ResizableGroup orientation="vertical" className="h-full">
            <ResizablePanel defaultSize="60" minSize="20" className="glass overflow-hidden rounded-[var(--radius-lg)]">
              {editor}
            </ResizablePanel>
            <ResizeHandle orientation="vertical" />
            <ResizablePanel defaultSize="40" minSize="15" className="glass overflow-hidden rounded-[var(--radius-lg)]">
              {output}
            </ResizablePanel>
          </ResizableGroup>
        </ResizablePanel>
      </ResizableGroup>
    </div>
  );
}

function StepLink({ to, label, icon }: { to?: ProblemSummary; label: string; icon: React.ReactNode }) {
  if (!to)
    return (
      <Button variant="ghost" size="icon" className="size-8" disabled aria-label={label}>
        {icon}
      </Button>
    );
  return (
    <Button asChild variant="ghost" size="icon" className="size-8">
      <Link href={`/problems/${to.slug}`} aria-label={`${label}: ${to.title}`} title={to.title}>
        {icon}
      </Link>
    </Button>
  );
}

function SampleBlock({ label, text }: { label: string; text: string }) {
  return (
    <div>
      <div className="mb-1 flex items-center justify-between text-[11px] uppercase tracking-wider text-fg-subtle">
        {label}
        <CopyButton text={text} label={`Copy ${label.toLowerCase()}`} />
      </div>
      <pre className="overflow-x-auto rounded-lg border border-border bg-bg-elevated/60 px-3 py-2 font-mono text-[13px] leading-5">{text}</pre>
    </div>
  );
}

function SubmissionHistory({ items, loading, signedIn }: { items: SubmissionListItem[] | null; loading: boolean; signedIn: boolean }) {
  if (!signedIn) return <p className="text-sm text-fg-muted">Sign in to see your submissions.</p>;
  if (loading && !items) return <Skeleton className="h-24 w-full" />;
  if (!items?.length) return <p className="text-sm text-fg-muted">No submissions yet. Your history will appear here.</p>;
  return (
    <ul className="divide-y divide-border overflow-hidden rounded-xl border border-border">
      {items.map((s) => (
        <li key={s.id} className="flex items-center gap-3 px-4 py-3 text-sm">
          <VerdictBadge v={s.verdict} />
          <span className="font-mono text-xs text-fg-subtle">{s.language}</span>
          <span className="ml-auto font-mono text-xs text-fg-muted">{formatMs(s.time_ms)}</span>
          <span className="font-mono text-xs text-fg-muted">{formatBytesKB(s.memory_kb)}</span>
          <span className="w-16 text-right text-xs text-fg-subtle">{timeAgo(s.created_at)}</span>
        </li>
      ))}
    </ul>
  );
}
