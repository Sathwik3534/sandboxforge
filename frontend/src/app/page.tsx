import { ArrowRight, Boxes, Cpu, Gauge, Lock, Radio, ShieldCheck, Sparkles, Zap } from "lucide-react";
import Link from "next/link";
import { FakeTerminal } from "@/components/landing/fake-terminal";
import { Reveal, RevealItem } from "@/components/landing/reveal";
import { MagneticButton } from "@/components/ui/button";
import { Card, NumberTicker, Spotlight } from "@/components/ui/primitives";

const FEATURES = [
  {
    icon: ShieldCheck,
    title: "Defense-in-depth sandbox",
    body: "Fresh container per test. Read-only rootfs, zero capabilities, no network, seccomp, cgroup limits, and an unforgeable result channel.",
  },
  {
    icon: Radio,
    title: "Live verdict timeline",
    body: "Queued → compiling → test 1/N streamed over SSE. Watch every test case land in real time.",
  },
  {
    icon: Boxes,
    title: "Scales horizontally",
    body: "Redis Streams consumer groups with priority lanes, retries, dead-lettering and crash recovery. Add workers, get throughput.",
  },
  {
    icon: Gauge,
    title: "Honest measurements",
    body: "CPU time and peak memory straight from cgroup v2 counters, compared against your peers with a runtime distribution.",
  },
  {
    icon: Cpu,
    title: "Four languages, data-driven",
    body: "Python, C++20, Java 21 and Node 22. Adding a language is one YAML entry.",
  },
  {
    icon: Lock,
    title: "Secure by default",
    body: "Argon2id, rotating refresh tokens with reuse detection, CSRF, strict CSP, audit log. Threat-modelled with STRIDE.",
  },
];

const STATS = [
  { value: 26, label: "adversarial attacks contained", suffix: "" },
  { value: 14, label: "isolation controls per run", suffix: "" },
  { value: 20, label: "curated problems", suffix: "" },
  { value: 4, label: "languages", suffix: "" },
];

export default function Home() {
  return (
    <div className="mx-auto max-w-[var(--content-max)] px-4 sm:px-6">
      {/* ------------------------------------------------------------ hero */}
      <section className="grid items-center gap-12 pb-20 pt-16 md:pt-24 lg:grid-cols-[1.05fr_1fr]">
        <div>
          <Link
            href="/problems"
            className="glass inline-flex items-center gap-2 rounded-full px-3 py-1 text-xs text-fg-muted transition-colors hover:text-fg"
          >
            <Sparkles className="size-3.5 text-accent" />
            New: gVisor runner &amp; live runtime distribution
            <ArrowRight className="size-3" />
          </Link>
          <h1 className="mt-6 text-[clamp(2.4rem,5.4vw,4.2rem)] font-semibold leading-[1.04] tracking-[-0.035em]">
            Run untrusted code.
            <br />
            <span className="text-gradient">Judge it beautifully.</span>
          </h1>
          <p className="mt-5 max-w-[34rem] text-[17px] leading-relaxed text-fg-muted">
            SandboxForge is an online judge built around a hardened, disposable sandbox. Write a solution, hit submit,
            and watch it compile and pass test after test, live.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-3">
            <MagneticButton asChild variant="primary" size="lg">
              <Link href="/problems">
                Start solving <ArrowRight />
              </Link>
            </MagneticButton>
            <MagneticButton asChild variant="secondary" size="lg">
              <Link href="/playground">
                <Zap /> Open playground
              </Link>
            </MagneticButton>
          </div>
          <p className="mt-6 text-xs text-fg-subtle">
            Press <span className="kbd">Ctrl K</span> anywhere to jump to a problem.
          </p>
        </div>
        <FakeTerminal />
      </section>

      {/* ------------------------------------------------------------ stats */}
      <Reveal className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {STATS.map((s) => (
          <RevealItem key={s.label}>
            <Card className="px-5 py-6">
              <div className="text-gradient text-4xl font-semibold tracking-tight">
                <NumberTicker value={s.value} suffix={s.suffix} />
              </div>
              <div className="mt-1 text-sm text-fg-muted">{s.label}</div>
            </Card>
          </RevealItem>
        ))}
      </Reveal>

      {/* ------------------------------------------------------------ features */}
      <section className="py-24">
        <Reveal className="mx-auto max-w-2xl text-center">
          <RevealItem>
            <p className="text-sm font-medium text-accent">Built like infrastructure</p>
          </RevealItem>
          <RevealItem>
            <h2 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">
              Every submission is hostile until proven otherwise.
            </h2>
          </RevealItem>
          <RevealItem>
            <p className="mt-4 text-fg-muted">
              Fork bombs, memory bombs, zip-bomb output, network probes, symlink tricks, ptrace — each one has a test
              in CI that proves it ends with the right verdict and zero host impact.
            </p>
          </RevealItem>
        </Reveal>
        <Reveal className="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f) => (
            <RevealItem key={f.title}>
              <Spotlight className="h-full rounded-[var(--radius-lg)]">
                <Card interactive className="relative h-full p-6">
                  <div className="mb-4 inline-flex size-10 items-center justify-center rounded-xl border border-border bg-surface-2">
                    <f.icon className="size-5 text-accent" />
                  </div>
                  <h3 className="font-semibold">{f.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-fg-muted">{f.body}</p>
                </Card>
              </Spotlight>
            </RevealItem>
          ))}
        </Reveal>
      </section>

      {/* ------------------------------------------------------------ pipeline */}
      <Reveal className="pb-24">
        <RevealItem>
          <Card className="overflow-hidden p-8 md:p-10">
            <div className="grid items-center gap-8 md:grid-cols-[1fr_1.3fr]">
              <div>
                <h2 className="text-2xl font-semibold tracking-tight">From keystroke to verdict</h2>
                <p className="mt-3 text-sm leading-relaxed text-fg-muted">
                  The API never executes code. It validates, rate-limits and enqueues; stateless workers pull jobs and
                  drive throwaway containers; results stream back to your browser.
                </p>
                <MagneticButton asChild variant="primary" className="mt-6">
                  <Link href="/signup">
                    Create a free account <ArrowRight />
                  </Link>
                </MagneticButton>
              </div>
              <ol className="grid gap-2 font-mono text-[13px]">
                {[
                  ["Browser", "Monaco editor · SSE"],
                  ["API", "FastAPI · auth · rate limits · backpressure"],
                  ["Queue", "Redis Streams · 2 lanes · retries · DLQ"],
                  ["Worker ×N", "consumer group · orphan reaper"],
                  ["Sandbox", "docker / gVisor · seccomp · cgroups"],
                ].map(([k, v], i) => (
                  <li key={k} className="flex items-center gap-3 rounded-lg border border-border bg-surface px-4 py-2.5">
                    <span className="grid size-6 place-items-center rounded-md bg-accent-soft text-[11px] text-accent">{i + 1}</span>
                    <span className="w-24 text-fg">{k}</span>
                    <span className="truncate text-fg-subtle">{v}</span>
                  </li>
                ))}
              </ol>
            </div>
          </Card>
        </RevealItem>
      </Reveal>

      <footer className="border-t border-border py-10 text-center text-xs text-fg-subtle">
        SandboxForge · built with a paranoid sandbox and a lot of motion design
      </footer>
    </div>
  );
}
