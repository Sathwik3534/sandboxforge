/** Fixed gradient mesh + floating orbs + film grain. Pure CSS (no JS), GPU-only transforms. */
export function Background() {
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
      <div
        className="absolute inset-0"
        style={{
          background:
            "radial-gradient(60% 50% at 15% 0%, var(--mesh-1), transparent 70%), radial-gradient(50% 40% at 90% 10%, var(--mesh-2), transparent 70%), radial-gradient(60% 50% at 50% 110%, var(--mesh-3), transparent 70%)",
        }}
      />
      <div
        className="absolute -left-[10vw] top-[8vh] size-[42vw] max-w-[620px] rounded-full opacity-60 blur-[90px] will-change-transform"
        style={{ background: "var(--mesh-1)", animation: "float-a 18s var(--ease-in-out) infinite" }}
      />
      <div
        className="absolute -right-[8vw] top-[30vh] size-[36vw] max-w-[540px] rounded-full opacity-60 blur-[90px] will-change-transform"
        style={{ background: "var(--mesh-2)", animation: "float-b 22s var(--ease-in-out) infinite" }}
      />
      <div
        className="absolute inset-0 opacity-[0.35]"
        style={{
          backgroundImage:
            "linear-gradient(var(--border) 1px, transparent 1px), linear-gradient(90deg, var(--border) 1px, transparent 1px)",
          backgroundSize: "56px 56px",
          maskImage: "radial-gradient(ellipse 80% 60% at 50% 0%, #000 30%, transparent 75%)",
          WebkitMaskImage: "radial-gradient(ellipse 80% 60% at 50% 0%, #000 30%, transparent 75%)",
        }}
      />
      <div className="noise absolute inset-0" />
    </div>
  );
}
