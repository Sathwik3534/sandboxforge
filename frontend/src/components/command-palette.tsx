"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Command } from "cmdk";
import { AnimatePresence, m } from "framer-motion";
import { Code2, Moon, PlayCircle, Search, Trophy, User } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { useTheme } from "@/components/theme-provider";
import { DifficultyBadge } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import { spring } from "@/lib/motion";
import type { ProblemSummary } from "@/lib/types";

const OPEN_EVENT = "sf:open-palette";
export const openCommandPalette = () => window.dispatchEvent(new Event(OPEN_EVENT));

export function CommandPalette() {
  const [open, setOpen] = useState(false);
  const [problems, setProblems] = useState<ProblemSummary[] | null>(null);
  const router = useRouter();
  const { toggle } = useTheme();
  const { user } = useAuth();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((o) => !o);
      }
    };
    const onOpen = () => setOpen(true);
    window.addEventListener("keydown", onKey);
    window.addEventListener(OPEN_EVENT, onOpen);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(OPEN_EVENT, onOpen);
    };
  }, []);

  useEffect(() => {
    if (open && problems === null) api<ProblemSummary[]>("/problems").then(setProblems).catch(() => setProblems([]));
  }, [open, problems]);

  const go = (href: string) => {
    setOpen(false);
    router.push(href);
  };

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <AnimatePresence>
        {open && (
          <Dialog.Portal forceMount>
            <Dialog.Overlay asChild forceMount>
              <m.div
                className="fixed inset-0 z-[90] bg-black/50 backdrop-blur-sm"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
              />
            </Dialog.Overlay>
            <Dialog.Content asChild forceMount aria-describedby={undefined}>
              <m.div
                className="glass fixed left-1/2 top-[14vh] z-[91] w-[min(640px,92vw)] -translate-x-1/2 overflow-hidden rounded-2xl bg-bg-elevated shadow-lg"
                initial={{ opacity: 0, scale: 0.96, y: -12 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.97, y: -8 }}
                transition={spring.snappy}
              >
                <Dialog.Title className="sr-only">Command palette</Dialog.Title>
                <Command loop className="[&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pb-1 [&_[cmdk-group-heading]]:pt-3 [&_[cmdk-group-heading]]:text-[11px] [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wider [&_[cmdk-group-heading]]:text-fg-subtle">
                  <div className="flex items-center gap-2 border-b border-border px-4">
                    <Search className="size-4 text-fg-subtle" />
                    <Command.Input
                      autoFocus
                      placeholder="Jump to a problem, page or action…"
                      className="h-12 w-full bg-transparent text-[15px] text-fg outline-none placeholder:text-fg-subtle"
                    />
                    <span className="kbd">Esc</span>
                  </div>
                  <Command.List className="max-h-[52vh] overflow-y-auto p-2">
                    <Command.Empty className="px-3 py-8 text-center text-sm text-fg-subtle">No results.</Command.Empty>
                    <Command.Group heading="Problems">
                      {problems === null
                        ? [0, 1, 2].map((i) => <div key={i} className="skeleton mx-2 my-2 h-7" />)
                        : problems.map((p) => (
                            <Item key={p.slug} value={`${p.title} ${p.tags.join(" ")}`} onSelect={() => go(`/problems/${p.slug}`)}>
                              <Code2 />
                              <span className="flex-1 truncate">{p.title}</span>
                              <DifficultyBadge d={p.difficulty} />
                            </Item>
                          ))}
                    </Command.Group>
                    <Command.Group heading="Navigate">
                      <Item onSelect={() => go("/playground")}>
                        <PlayCircle /> Playground
                      </Item>
                      <Item onSelect={() => go("/leaderboard")}>
                        <Trophy /> Leaderboard
                      </Item>
                      {user && (
                        <Item onSelect={() => go(`/u/${user.username}`)}>
                          <User /> My profile
                        </Item>
                      )}
                    </Command.Group>
                    <Command.Group heading="Actions">
                      <Item
                        onSelect={() => {
                          setOpen(false);
                          toggle();
                        }}
                      >
                        <Moon /> Toggle theme
                      </Item>
                    </Command.Group>
                  </Command.List>
                </Command>
              </m.div>
            </Dialog.Content>
          </Dialog.Portal>
        )}
      </AnimatePresence>
    </Dialog.Root>
  );
}

function Item({ children, onSelect, value }: { children: React.ReactNode; onSelect: () => void; value?: string }) {
  return (
    <Command.Item
      value={value}
      onSelect={onSelect}
      className="flex cursor-pointer items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-fg-muted data-[selected=true]:bg-surface-2 data-[selected=true]:text-fg [&_svg]:size-4"
    >
      {children}
    </Command.Item>
  );
}
