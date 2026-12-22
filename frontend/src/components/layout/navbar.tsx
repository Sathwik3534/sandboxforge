"use client";

import { AnimatePresence, m } from "framer-motion";
import { Command, LogOut, Menu, Moon, Shield, Sun, User as UserIcon } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { useTheme } from "@/components/theme-provider";
import { Button } from "@/components/ui/button";
import { openCommandPalette } from "@/components/command-palette";
import { spring } from "@/lib/motion";
import { cn } from "@/lib/utils";

const LINKS = [
  { href: "/problems", label: "Targets" },
  { href: "/playground", label: "Console" },
  { href: "/leaderboard", label: "Ranks" },
];

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 font-semibold tracking-tight", className)}>
      <span className="notch bg-accent px-2 text-[var(--accent-fg)]">SF</span>
      <span className="font-display text-[13px] font-normal tracking-normal max-[420px]:hidden">SANDBOX//FORGE</span>
    </span>
  );
}

export function ThemeToggle() {
  const { theme, toggle } = useTheme();
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
      onClick={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        toggle({ x: r.left + r.width / 2, y: r.top + r.height / 2 });
      }}
    >
      <AnimatePresence mode="wait" initial={false}>
        <m.span
          key={theme}
          initial={{ rotate: -90, scale: 0.5, opacity: 0 }}
          animate={{ rotate: 0, scale: 1, opacity: 1 }}
          exit={{ rotate: 90, scale: 0.5, opacity: 0 }}
          transition={spring.snappy}
        >
          {theme === "dark" ? <Moon /> : <Sun />}
        </m.span>
      </AnimatePresence>
    </Button>
  );
}

export function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading, logout } = useAuth();
  const [menu, setMenu] = useState<"account" | "nav" | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  // Close the open menu on Escape or a click outside it (keyboard + pointer users).
  useEffect(() => {
    if (!menu) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMenu(null);
    const onDown = (e: PointerEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenu(null);
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onDown);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("pointerdown", onDown);
    };
  }, [menu]);

  return (
    <header className="border-border fixed inset-x-0 top-0 z-50 h-[var(--nav-h)] border-b bg-[var(--overlay)]">
      <nav className="mx-auto flex h-full max-w-[1400px] items-center gap-2 px-4 sm:px-6 md:gap-6" aria-label="Main">
        <Link href="/" className="flex rounded-md" aria-label="SandboxForge home">
          <Logo />
        </Link>
        <ul className="hidden items-center gap-1 md:flex">
          {LINKS.map((l) => {
            const active = pathname.startsWith(l.href);
            return (
              <li key={l.href}>
                <Link
                  href={l.href}
                  className={cn(
                    "relative rounded-md px-3 py-1.5 text-sm transition-colors",
                    active ? "text-fg" : "text-fg-muted hover:text-fg",
                  )}
                  aria-current={active ? "page" : undefined}
                >
                  {active && (
                    <m.span
                      layoutId="nav-pill"
                      transition={spring.snappy}
                      className="border-border bg-surface-2 absolute inset-0 -z-10 rounded-md border"
                    />
                  )}
                  {l.label}
                </Link>
              </li>
            );
          })}
        </ul>
        <div className="ml-auto flex items-center gap-1 sm:gap-1.5" ref={menuRef}>
          <button
            type="button"
            onClick={openCommandPalette}
            className="border-border bg-surface text-fg-subtle hover:border-border-strong hover:text-fg-muted hidden h-8 items-center gap-2 rounded-md border px-2.5 text-[13px] transition-colors sm:flex"
            aria-keyshortcuts="Control+K"
          >
            <Command className="size-3.5" />
            <span>Find target</span>
            <span className="kbd ml-3">Ctrl K</span>
          </button>
          <ThemeToggle />
          {/* fixed-width, right-aligned slot: swapping skeleton -> buttons/avatar never shifts layout (CLS) */}
          <div className="flex w-[92px] items-center justify-end gap-1.5 sm:w-[176px]">
            {loading ? (
              <div className="skeleton h-8 w-full" />
            ) : user ? (
              <div className="relative">
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setMenu(menu === "account" ? null : "account")}
                  aria-expanded={menu === "account"}
                  aria-haspopup="menu"
                >
                  <span className="bg-accent-gradient grid size-6 place-items-center rounded-full text-[11px] font-semibold text-[var(--accent-fg)] uppercase">
                    {user.username[0]}
                  </span>
                  <span className="hidden max-w-[104px] truncate sm:inline">{user.username}</span>
                </Button>
                <Dropdown open={menu === "account"}>
                  <MenuItem href={`/u/${user.username}`} icon={<UserIcon />} onClick={() => setMenu(null)}>
                    Profile
                  </MenuItem>
                  <MenuItem href="/submissions" icon={<Command />} onClick={() => setMenu(null)}>
                    My submissions
                  </MenuItem>
                  {user.role === "admin" && (
                    <MenuItem href="/admin" icon={<Shield />} onClick={() => setMenu(null)}>
                      Admin
                    </MenuItem>
                  )}
                  <button
                    role="menuitem"
                    onClick={async () => {
                      setMenu(null);
                      await logout();
                      router.push("/");
                    }}
                    className="text-fg-muted hover:bg-surface-2 hover:text-fg flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-sm [&_svg]:size-4"
                  >
                    <LogOut /> Sign out
                  </button>
                </Dropdown>
              </div>
            ) : (
              <>
                <Button asChild variant="ghost" size="sm" className="max-sm:hidden">
                  <Link href="/login">Sign in</Link>
                </Button>
                <Button asChild variant="primary" size="sm">
                  <Link href="/signup">Enter</Link>
                </Button>
              </>
            )}
          </div>
          <div className="relative md:hidden">
            <Button
              variant="ghost"
              size="icon"
              aria-label="Menu"
              aria-expanded={menu === "nav"}
              aria-haspopup="menu"
              onClick={() => setMenu(menu === "nav" ? null : "nav")}
            >
              <Menu />
            </Button>
            <Dropdown open={menu === "nav"}>
              {[...LINKS, ...(user ? [] : [{ href: "/login", label: "Sign in" }])].map((l) => (
                <MenuItem key={l.href} href={l.href} onClick={() => setMenu(null)}>
                  {l.label}
                </MenuItem>
              ))}
            </Dropdown>
          </div>
        </div>
      </nav>
    </header>
  );
}

function Dropdown({ open, children }: { open: boolean; children: React.ReactNode }) {
  return (
    <AnimatePresence>
      {open && (
        <m.div
          role="menu"
          initial={{ opacity: 0, y: -6, scale: 0.97 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: -6, scale: 0.97 }}
          transition={{ duration: 0.16 }}
          className="glass bg-bg-elevated absolute right-0 mt-2 w-48 origin-top-right rounded-xl p-1 shadow-lg"
        >
          {children}
        </m.div>
      )}
    </AnimatePresence>
  );
}

function MenuItem({
  href,
  icon,
  children,
  onClick,
}: {
  href: string;
  icon?: React.ReactNode;
  children: React.ReactNode;
  onClick: () => void;
}) {
  return (
    <Link
      role="menuitem"
      href={href}
      onClick={onClick}
      className="text-fg-muted hover:bg-surface-2 hover:text-fg flex items-center gap-2 rounded-lg px-2.5 py-2 text-sm [&_svg]:size-4"
    >
      {icon}
      {children}
    </Link>
  );
}
