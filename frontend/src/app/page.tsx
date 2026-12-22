import Link from "next/link";
import { FakeTerminal } from "@/components/landing/fake-terminal";
import { Button } from "@/components/ui/button";

// Slugs are problem tags: each row opens /problems filtered to that topic.
const VECTORS = [
  ["crypto", "Crypto"],
  ["packets", "Packets"],
  ["logs", "Logs"],
  ["memory", "Memory"],
  ["network", "Network"],
  ["graph", "Graphs"],
  ["emulation", "Emulation"],
  ["dynamic-programming", "Dynamic programming"],
];

const CONTAINMENT = [
  ["Network", "none"],
  ["Capabilities", "0"],
  ["Filesystem", "read-only"],
  ["Swap", "off"],
  ["User", "uid 10001"],
  ["Syscalls", "filtered"],
  ["Lifetime", "one test, then destroyed"],
];

/** Wireframe globe behind the headline. */
function Globe() {
  return (
    <svg
      viewBox="-100 -100 200 200"
      className="text-accent absolute -top-6 -right-24 w-[min(92vw,620px)] opacity-30"
      fill="none"
      stroke="currentColor"
      strokeWidth="0.5"
      aria-hidden
    >
      <g transform="rotate(-18)">
        {[95, 80, 58, 30, 0].map((rx) => (
          <ellipse key={rx} rx={rx} ry="95" />
        ))}
        {[-76, -52, -26, 0, 26, 52, 76].map((y) => (
          <ellipse key={y} cy={y} rx={Math.sqrt(95 ** 2 - y ** 2).toFixed(1)} ry={(95 - Math.abs(y)) * 0.12} />
        ))}
      </g>
    </svg>
  );
}

export default function Home() {
  return (
    <div className="mx-auto max-w-[1400px] px-4 sm:px-6">
      <section className="relative py-12 md:py-20">
        <Globe />
        <div className="text-fg-muted mb-8 flex items-center gap-4 text-xs">
          <span className="barcode h-7 w-28 shrink-0" aria-hidden />
          <span>4 runtimes // 26 attacks contained // 0 network</span>
        </div>
        <h1 className="relative text-[clamp(1.4rem,6.7vw,5.5rem)] leading-[1.3]">
          Hostile until
          <br />
          <span className="text-gradient">proven correct</span>
        </h1>
        <div className="relative mt-10 grid gap-10 lg:grid-cols-[1fr_1.2fr]">
          <div>
            <p className="text-fg-muted max-w-[34rem] leading-relaxed">
              Your code goes in a sealed container with no network, no privileges and a hard clock. It survives every
              hidden test or it dies on record.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Button asChild variant="primary" size="lg">
                <Link href="/problems">Pick a target</Link>
              </Button>
              <Button asChild variant="outline" size="lg">
                <Link href="/playground">Open console</Link>
              </Button>
            </div>
          </div>
          <FakeTerminal />
        </div>
      </section>

      <section className="grid gap-12 pb-20 lg:grid-cols-2">
        <div>
          <h2 className="border-fg border-b-2 pb-3 text-xl">Vectors</h2>
          <ul>
            {VECTORS.map(([slug, name], i) => (
              <li key={slug}>
                <Link
                  href={`/problems?topic=${slug}`}
                  className="border-border hover:bg-accent flex gap-4 border-b px-2 py-3 hover:text-[var(--accent-fg)]"
                >
                  <span className="opacity-60">0x{(i + 1).toString(16).padStart(2, "0")}</span>
                  <span className="flex-1">{name}</span>
                  <span aria-hidden>-&gt;</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h2 className="border-fg border-b-2 pb-3 text-xl">Containment</h2>
          <dl>
            {CONTAINMENT.map(([k, v]) => (
              <div key={k} className="border-border flex justify-between gap-4 border-b px-2 py-3">
                <dt className="text-fg-subtle">{k}</dt>
                <dd className="text-right">{v}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>
    </div>
  );
}
