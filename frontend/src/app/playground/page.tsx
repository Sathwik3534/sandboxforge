"use client";

import { m } from "framer-motion";
import { Keyboard, Loader2, Play, Terminal } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { useAuth } from "@/components/auth-provider";
import { CodeEditor } from "@/components/problem/code-editor";
import { LanguageSelect } from "@/components/problem/language-select";
import { Button } from "@/components/ui/button";
import { CopyButton, Skeleton, VerdictBadge } from "@/components/ui/primitives";
import { ResizableGroup, ResizablePanel, ResizeHandle } from "@/components/ui/resizable";
import { api, ApiError } from "@/lib/api";
import { useApi, useJudgeStream, useLocalStorage } from "@/lib/hooks";
import type { Language } from "@/lib/types";
import { cn, formatBytesKB, formatMs } from "@/lib/utils";

const PHASE_LABEL: Record<string, string> = {
  queued: "Queued…",
  compiling: "Compiling…",
  running: "Running in sandbox…",
};

export default function PlaygroundPage() {
  const { user } = useAuth();
  const router = useRouter();
  const languages = useApi<Language[]>("/languages");
  const [lang, setLang] = useLocalStorage("sf:pg:lang", "python");
  const [codes, setCodes] = useLocalStorage<Record<string, string>>("sf:pg:code", {});
  const [stdin, setStdin] = useLocalStorage("sf:pg:stdin", "");
  const [vim, setVim] = useLocalStorage("sf:vim", false);
  const [jobId, setJobId] = useState<string | null>(null);
  const stream = useJudgeStream("playground", jobId);
  const current = languages.data?.find((l) => l.key === lang);
  const code = codes[lang] ?? current?.template ?? "";
  const busy = !!jobId && !["done", "error", "idle"].includes(stream.phase);
  const res = stream.playground;

  async function run() {
    if (!user) return router.push("/login?next=/playground");
    if (busy) return;
    try {
      const job = await api<{ id: string }>("/playground", { method: "POST", body: { language: lang, source: code, stdin } });
      setJobId(job.id);
    } catch (e) {
      toast.error("Could not run", { description: (e as ApiError).message });
    }
  }

  return (
    <div className="h-[calc(100dvh-var(--nav-h))] p-2">
      <ResizableGroup orientation="horizontal" className="h-full">
        <ResizablePanel defaultSize="60" minSize="30" className="glass flex flex-col overflow-hidden rounded-[var(--radius-lg)]">
          <div className="flex items-center gap-2 border-b border-border px-3 py-2">
            <Terminal className="size-4 text-accent" />
            <span className="mr-2 text-sm font-medium">Playground</span>
            {languages.data ? <LanguageSelect languages={languages.data} value={lang} onChange={setLang} /> : <Skeleton className="h-8 w-32" />}
            <Button variant="ghost" size="sm" onClick={() => setVim(!vim)} aria-pressed={vim} className={cn(vim && "text-accent")}>
              <Keyboard /> Vim
            </Button>
            <Button className="ml-auto" size="sm" variant="primary" onClick={run} disabled={busy} data-testid="pg-run">
              {busy ? <Loader2 className="animate-spin" /> : <Play />} Run
            </Button>
          </div>
          <div className="gradient-ring min-h-0 flex-1" data-active={busy ? "true" : undefined}>
            <CodeEditor
              value={code}
              onChange={(v) => setCodes((c) => ({ ...c, [lang]: v }))}
              language={current?.monaco ?? lang}
              vim={vim}
              onRun={run}
              onSubmit={run}
            />
          </div>
        </ResizablePanel>
        <ResizeHandle />
        <ResizablePanel defaultSize="40" minSize="20">
          <ResizableGroup orientation="vertical" className="h-full">
            <ResizablePanel defaultSize="40" minSize="15" className="glass flex flex-col overflow-hidden rounded-[var(--radius-lg)]">
              <div className="border-b border-border px-4 py-2.5 text-[13px] font-medium text-fg-muted">stdin</div>
              <textarea
                value={stdin}
                onChange={(e) => setStdin(e.target.value)}
                spellCheck={false}
                aria-label="Standard input"
                placeholder="Input passed to your program…"
                className="min-h-0 flex-1 resize-none bg-transparent p-4 font-mono text-[13px] leading-5 outline-none placeholder:text-fg-subtle"
              />
            </ResizablePanel>
            <ResizeHandle orientation="vertical" />
            <ResizablePanel defaultSize="60" minSize="15" className="glass flex flex-col overflow-hidden rounded-[var(--radius-lg)]">
              <div className="flex items-center gap-3 border-b border-border px-4 py-2.5 text-[13px]">
                <span className="font-medium text-fg-muted">Output</span>
                {res && res.verdict !== "AC" && <VerdictBadge v={res.verdict} />}
                {res && (
                  <span className="ml-auto font-mono text-xs text-fg-subtle">
                    exit {res.exit_code} · {formatMs(res.time_ms)} · {formatBytesKB(res.memory_kb)}
                  </span>
                )}
                {res?.stdout && <CopyButton text={res.stdout} label="Copy output" />}
              </div>
              <div className="min-h-0 flex-1 overflow-auto p-4 font-mono text-[13px] leading-5" aria-live="polite" data-testid="pg-output">
                {busy && (
                  <m.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex items-center gap-2 text-fg-muted">
                    <span className="size-2 animate-pulse rounded-full bg-accent" /> {PHASE_LABEL[stream.phase] ?? "Working…"}
                  </m.div>
                )}
                {!jobId && <p className="text-fg-subtle">Press Run (Ctrl+Enter) to execute in a fresh sandbox.</p>}
                {res && (
                  <m.div initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} className="space-y-3">
                    {res.compile_output && res.verdict === "CE" && <pre className="whitespace-pre-wrap text-danger">{res.compile_output}</pre>}
                    {/* program output is always rendered as text: React escapes it (no XSS) */}
                    <pre className="whitespace-pre-wrap break-all text-fg">{res.stdout}</pre>
                    {res.stdout_truncated && <p className="text-xs text-warning">Output truncated.</p>}
                    {res.stderr && <pre className="whitespace-pre-wrap break-all text-danger/90">{res.stderr}</pre>}
                  </m.div>
                )}
                {stream.phase === "error" && <p className="text-danger">{stream.error}</p>}
              </div>
            </ResizablePanel>
          </ResizableGroup>
        </ResizablePanel>
      </ResizableGroup>
    </div>
  );
}
