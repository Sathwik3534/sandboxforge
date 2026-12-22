"use client";

import { AnimatePresence, m } from "framer-motion";
import { ChevronLeft, Eye, Plus, Save, Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Markdown } from "@/components/problem/markdown";
import { Button } from "@/components/ui/button";
import { Card, Input, Skeleton } from "@/components/ui/primitives";
import { api, ApiError } from "@/lib/api";
import type { Difficulty } from "@/lib/types";

interface TestIn {
  input: string;
  expected: string;
  is_sample: boolean;
  explanation: string | null;
}
interface ProblemForm {
  id?: number;
  slug: string;
  title: string;
  statement_md: string;
  difficulty: Difficulty;
  tags: string[];
  time_limit_ms: number;
  memory_limit_mb: number;
  checker: "exact" | "whitespace" | "float" | "custom";
  checker_source: string | null;
  float_tolerance: number;
  starter_code: Record<string, string>;
  is_published: boolean;
  tests: TestIn[];
}

const EMPTY: ProblemForm = {
  slug: "",
  title: "",
  statement_md: "Describe the task. Supports **Markdown** and $\\LaTeX$ math.\n\n### Input\n\n### Output\n",
  difficulty: "easy",
  tags: [],
  time_limit_ms: 1000,
  memory_limit_mb: 256,
  checker: "whitespace",
  checker_source: null,
  float_tolerance: 1e-6,
  starter_code: {},
  is_published: false,
  tests: [{ input: "", expected: "", is_sample: true, explanation: null }],
};

const fieldCls =
  "w-full rounded-[var(--radius-md)] border border-border bg-surface px-3 py-2 text-sm outline-none focus:border-accent";

export default function AdminProblemEditor() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const isNew = id === "new";
  const [form, setForm] = useState<ProblemForm | null>(isNew ? EMPTY : null);
  const [preview, setPreview] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!isNew) api<ProblemForm>(`/admin/problems/${id}`).then(setForm).catch((e) => toast.error(e.message));
  }, [id, isNew]);

  if (!form) return <Skeleton className="mx-auto mt-16 h-60 max-w-4xl" />;
  const set = <K extends keyof ProblemForm>(k: K, v: ProblemForm[K]) => setForm({ ...form, [k]: v });
  const setTest = (i: number, patch: Partial<TestIn>) =>
    set("tests", form.tests.map((t, j) => (j === i ? { ...t, ...patch } : t)));

  async function save() {
    setSaving(true);
    try {
      const body = { ...form, id: undefined };
      const out = isNew
        ? await api<ProblemForm>("/admin/problems", { method: "POST", body })
        : await api<ProblemForm>(`/admin/problems/${id}`, { method: "PUT", body });
      toast.success("Saved");
      if (isNew) router.replace(`/admin/problems/${out.id}`);
      else setForm(out);
    } catch (e) {
      const err = e as ApiError;
      toast.error("Save failed", { description: typeof err.detail === "string" ? err.detail : JSON.stringify(err.detail).slice(0, 300) });
    } finally {
      setSaving(false);
    }
  }

  async function remove() {
    if (!window.confirm(`Delete "${form?.title}" and all its submissions? This cannot be undone.`)) return;
    await api(`/admin/problems/${id}`, { method: "DELETE" });
    toast.success("Deleted");
    router.push("/admin");
  }

  return (
    <div className="mx-auto max-w-[1100px] px-4 py-10 sm:px-6">
      <div className="flex flex-wrap items-center gap-3">
        <Button asChild variant="ghost" size="icon">
          <Link href="/admin" aria-label="Back to admin">
            <ChevronLeft />
          </Link>
        </Button>
        <h1 className="text-2xl font-semibold tracking-tight">{isNew ? "New problem" : `Edit: ${form.title}`}</h1>
        <div className="ml-auto flex gap-2">
          {!isNew && (
            <Button variant="danger" onClick={remove}>
              <Trash2 /> Delete
            </Button>
          )}
          <Button variant="primary" onClick={save} disabled={saving}>
            <Save /> {saving ? "Saving…" : "Save"}
          </Button>
        </div>
      </div>

      <div className="mt-6 grid gap-5 lg:grid-cols-[1.2fr_1fr]">
        <Card className="space-y-4 p-5">
          <div className="grid gap-4 sm:grid-cols-2">
            <Input id="title" label="Title" value={form.title} onChange={(e) => set("title", e.target.value)} />
            <Input id="slug" label="Slug" value={form.slug} onChange={(e) => set("slug", e.target.value)} placeholder="dead-drop" />
          </div>
          <div className="grid gap-4 sm:grid-cols-4">
            <label className="space-y-1.5 text-[13px] text-fg-muted">
              Difficulty
              <select className={fieldCls} value={form.difficulty} onChange={(e) => set("difficulty", e.target.value as Difficulty)}>
                <option value="easy">easy</option>
                <option value="medium">medium</option>
                <option value="hard">hard</option>
              </select>
            </label>
            <Input id="tl" label="Time (ms)" type="number" value={form.time_limit_ms} onChange={(e) => set("time_limit_ms", Number(e.target.value))} />
            <Input id="ml" label="Memory (MB)" type="number" value={form.memory_limit_mb} onChange={(e) => set("memory_limit_mb", Number(e.target.value))} />
            <label className="space-y-1.5 text-[13px] text-fg-muted">
              Checker
              <select className={fieldCls} value={form.checker} onChange={(e) => set("checker", e.target.value as ProblemForm["checker"])}>
                <option value="whitespace">whitespace-insensitive</option>
                <option value="exact">exact</option>
                <option value="float">float tolerance</option>
                <option value="custom">custom (Python)</option>
              </select>
            </label>
          </div>
          <Input id="tags" label="Tags (comma separated)" value={form.tags.join(", ")} onChange={(e) => set("tags", e.target.value.split(",").map((t) => t.trim()).filter(Boolean))} />
          {form.checker === "float" && (
            <Input id="tol" label="Tolerance" type="number" step="any" value={form.float_tolerance} onChange={(e) => set("float_tolerance", Number(e.target.value))} />
          )}
          {form.checker === "custom" && (
            <label className="block space-y-1.5 text-[13px] text-fg-muted">
              Custom checker — runs in the sandbox as <code>python3 checker.py input.txt expected.txt output.txt</code>; exit 0 = accepted
              <textarea className={`${fieldCls} h-40 font-mono`} value={form.checker_source ?? ""} onChange={(e) => set("checker_source", e.target.value)} />
            </label>
          )}
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={form.is_published} onChange={(e) => set("is_published", e.target.checked)} className="accent-[var(--accent)]" />
            Published
          </label>
          <div>
            <div className="mb-1.5 flex items-center justify-between text-[13px] text-fg-muted">
              Statement (Markdown + KaTeX)
              <Button size="sm" variant="ghost" onClick={() => setPreview(!preview)}>
                <Eye /> {preview ? "Edit" : "Preview"}
              </Button>
            </div>
            {preview ? (
              <div className="rounded-[var(--radius-md)] border border-border p-4">
                <Markdown>{form.statement_md}</Markdown>
              </div>
            ) : (
              <textarea className={`${fieldCls} h-72 font-mono`} value={form.statement_md} onChange={(e) => set("statement_md", e.target.value)} />
            )}
          </div>
        </Card>

        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-medium">Test cases ({form.tests.length})</h2>
            <Button size="sm" onClick={() => set("tests", [...form.tests, { input: "", expected: "", is_sample: false, explanation: null }])}>
              <Plus /> Add
            </Button>
          </div>
          <ul className="max-h-[70vh] space-y-3 overflow-y-auto pr-1">
            <AnimatePresence initial={false}>
              {form.tests.map((t, i) => (
                <m.li
                  key={i}
                  layout
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: "auto" }}
                  exit={{ opacity: 0, height: 0 }}
                  className="rounded-xl border border-border bg-surface p-3"
                >
                  <div className="mb-2 flex items-center gap-2 text-xs">
                    <span className="font-mono text-fg-subtle">#{i + 1}</span>
                    <label className="flex items-center gap-1.5">
                      <input type="checkbox" checked={t.is_sample} onChange={(e) => setTest(i, { is_sample: e.target.checked })} className="accent-[var(--accent)]" />
                      sample (visible)
                    </label>
                    <button
                      type="button"
                      className="ml-auto text-fg-subtle hover:text-danger"
                      onClick={() => set("tests", form.tests.filter((_, j) => j !== i))}
                      aria-label={`Remove test ${i + 1}`}
                    >
                      <Trash2 className="size-3.5" />
                    </button>
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2">
                    <textarea aria-label="input" placeholder="input" className={`${fieldCls} h-20 font-mono text-xs`} value={t.input} onChange={(e) => setTest(i, { input: e.target.value })} />
                    <textarea aria-label="expected output" placeholder="expected output" className={`${fieldCls} h-20 font-mono text-xs`} value={t.expected} onChange={(e) => setTest(i, { expected: e.target.value })} />
                  </div>
                </m.li>
              ))}
            </AnimatePresence>
          </ul>
        </Card>
      </div>
    </div>
  );
}
