"use client";

import { m } from "framer-motion";
import { useId } from "react";
import { spring } from "@/lib/motion";
import { cn } from "@/lib/utils";

/**
 * Accessible tabs (roving tablist) with a shared-layout animated underline.
 */
export function Tabs<T extends string>({
  tabs,
  value,
  onChange,
  className,
  size = "md",
}: {
  tabs: { value: T; label: React.ReactNode }[];
  value: T;
  onChange: (v: T) => void;
  className?: string;
  size?: "sm" | "md";
}) {
  const id = useId();
  const idx = tabs.findIndex((t) => t.value === value);
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    const next = (idx + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
    onChange(tabs[next].value);
    document.getElementById(`${id}-${tabs[next].value}`)?.focus();
  };
  return (
    <div role="tablist" onKeyDown={onKey} className={cn("relative flex items-center gap-1", className)}>
      {tabs.map((t) => {
        const active = t.value === value;
        return (
          <button
            key={t.value}
            id={`${id}-${t.value}`}
            role="tab"
            type="button"
            aria-selected={active}
            tabIndex={active ? 0 : -1}
            onClick={() => onChange(t.value)}
            className={cn(
              "relative rounded-md font-medium transition-colors",
              size === "sm" ? "px-2.5 py-1.5 text-[13px]" : "px-3 py-2 text-sm",
              active ? "text-fg" : "text-fg-subtle hover:text-fg-muted",
            )}
          >
            <span className="relative z-10 inline-flex items-center gap-1.5">{t.label}</span>
            {active && (
              <m.span
                layoutId={`${id}-underline`}
                transition={spring.snappy}
                className="absolute inset-x-2 -bottom-[5px] h-[2px] rounded-full bg-accent-gradient"
              />
            )}
          </button>
        );
      })}
    </div>
  );
}
