"use client";

import type { Language } from "@/lib/types";

export function LanguageSelect({
  languages,
  value,
  onChange,
}: {
  languages: Language[];
  value: string;
  onChange: (key: string) => void;
}) {
  return (
    <label className="relative">
      <span className="sr-only">Language</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        data-testid="language-select"
        className="h-8 appearance-none max-sm:w-28 rounded-md border border-border bg-surface pl-3 pr-8 text-[13px] text-fg outline-none transition-colors hover:border-border-strong focus-visible:border-accent"
      >
        {languages.map((l) => (
          <option key={l.key} value={l.key} className="bg-bg-elevated">
            {l.display_name}
          </option>
        ))}
      </select>
      <svg className="pointer-events-none absolute right-2.5 top-1/2 size-3 -translate-y-1/2 text-fg-subtle" viewBox="0 0 12 12" aria-hidden>
        <path d="M3 4.5L6 7.5L9 4.5" stroke="currentColor" strokeWidth="1.5" fill="none" strokeLinecap="round" />
      </svg>
    </label>
  );
}
