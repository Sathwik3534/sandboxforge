"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, eventsUrl } from "@/lib/api";
import type { JudgeEvent, PlaygroundResult, Submission, TestResult, VerdictCode } from "@/lib/types";

/** Minimal data hook: fetch on mount / key change, expose reload. */
export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [loading, setLoading] = useState(!!path);
  const load = useCallback(async () => {
    if (!path) return;
    setLoading(true);
    try {
      setData(await api<T>(path));
      setError(null);
    } catch (e) {
      setError(e as Error);
    } finally {
      setLoading(false);
    }
  }, [path]);
  useEffect(() => {
    void load();
  }, [load]);
  return { data, error, loading, reload: load, setData };
}

export type Phase = "idle" | "queued" | "compiling" | "running" | "done" | "error";

export interface JudgeState {
  phase: Phase;
  total: number;
  current: number;
  tests: TestResult[];
  verdict: VerdictCode | null;
  compileOutput: string;
  timeMs: number | null;
  memoryKb: number | null;
  error: string | null;
  playground: PlaygroundResult | null;
}

const INITIAL: JudgeState = {
  phase: "idle",
  total: 0,
  current: -1,
  tests: [],
  verdict: null,
  compileOutput: "",
  timeMs: null,
  memoryKb: null,
  error: null,
  playground: null,
};

function reduce(s: JudgeState, e: JudgeEvent): JudgeState {
  switch (e.type) {
    case "queued":
      return { ...s, phase: "queued" };
    case "compiling":
      return { ...s, phase: "compiling" };
    case "compiled":
      return { ...s, compileOutput: e.output, phase: e.ok ? s.phase : "compiling" };
    case "running":
      return { ...s, phase: "running", total: e.total, current: e.index };
    case "test_result": {
      const { type: _t, seq: _s, ...r } = e;
      return { ...s, tests: [...s.tests.filter((t) => t.index !== r.index), r] };
    }
    case "done":
      return {
        ...s,
        phase: "done",
        verdict: e.verdict,
        timeMs: e.time_ms ?? e.result?.time_ms ?? s.timeMs,
        memoryKb: e.memory_kb ?? e.result?.memory_kb ?? s.memoryKb,
        compileOutput: e.compile_output ?? e.result?.compile_output ?? s.compileOutput,
        total: e.total ?? s.total,
        playground: e.result ?? null,
      };
    case "error":
      return { ...s, phase: "error", verdict: "IE", error: e.message };
    case "snapshot": {
      const sub: Submission = e.submission;
      return {
        ...s,
        phase: sub.status === "failed" ? "error" : "done",
        verdict: sub.verdict,
        total: sub.total,
        tests: sub.results,
        compileOutput: sub.compile_output ?? "",
        timeMs: sub.time_ms,
        memoryKb: sub.memory_kb,
      };
    }
  }
}

/** Follow a submission/playground job over SSE, reconnecting on network blips. */
export function useJudgeStream(kind: "submissions" | "playground", id: string | null) {
  const [state, setState] = useState<JudgeState>(INITIAL);
  const seen = useRef<Set<number>>(new Set());

  useEffect(() => {
    setState(id ? { ...INITIAL, phase: "queued" } : INITIAL);
    seen.current = new Set();
    if (!id) return;
    let es: EventSource | null = null;
    let closed = false;
    let retries = 0;
    const connect = () => {
      es = new EventSource(eventsUrl(kind, id), { withCredentials: true });
      es.onmessage = (msg) => {
        retries = 0;
        const ev = JSON.parse(msg.data) as JudgeEvent;
        if (typeof ev.seq === "number") {
          if (seen.current.has(ev.seq)) return; // replayed after reconnect
          seen.current.add(ev.seq);
        }
        setState((s) => reduce(s, ev));
        if (ev.type === "done" || ev.type === "error" || ev.type === "snapshot") {
          closed = true;
          es?.close();
        }
      };
      es.onerror = () => {
        es?.close();
        if (closed || retries > 6) return;
        retries++;
        window.setTimeout(connect, Math.min(8000, 400 * 2 ** retries));
      };
    };
    connect();
    return () => {
      closed = true;
      es?.close();
    };
  }, [kind, id]);

  return state;
}

/** Persist a value in localStorage (SSR-safe). */
export function useLocalStorage<T>(key: string, initial: T) {
  const [value, setValue] = useState<T>(initial);
  const loaded = useRef(false);
  useEffect(() => {
    try {
      const raw = localStorage.getItem(key);
      setValue(raw !== null ? (JSON.parse(raw) as T) : initial);
    } catch {
      setValue(initial);
    }
    loaded.current = true;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  useEffect(() => {
    if (!loaded.current) return;
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      /* quota / private mode */
    }
  }, [key, value]);
  return [value, setValue] as const;
}
