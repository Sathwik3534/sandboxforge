"use client";

import { AnimatePresence, m } from "framer-motion";
import { Command, LogOut, Moon, Shield, Sun, User as UserIcon } from "lucide-react";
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
  { href: "/problems", label: "Problems" },
  { href: "/playground", label: "Playground" },
  { href: "/leaderboard", label: "Leaderboard" },
];

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 font-semibold tracking-tight", className)}>
      <svg viewBox="0 0 24 24" className="size-6" aria-hidden>
        <defs>
          <linearGradient id="logo-g" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="var(--accent-from)" />
            <stop offset="1" stopColor="var(--accent-to)" />
          </linearGradient>
        </defs>
        <rect x="2" y="2" width="20" height="20" rx="6" fill="url(#logo-g)" />
        <path
          d="M8 9l-2.5 3L8 15M16 9l2.5 3L16 15M13.2 7.5l-2.4 9"
          stroke="#fff"
          strokeWidth="1.7"
          fill="none"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <span>SandboxForge</span>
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
  const [menu, setMenu] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  // Close the account menu on Escape or a click outside it (keyboard + pointer users).
  useEffect(() => {
    if (!menu) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMenu(false);
    const onDown = (e: PointerEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenu(false);
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onDown);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("pointerdown", onDown);
    };
  }, [menu]);

  return (
    <header className="border-border fixed inset-x-0 top-0 z-50 h-[var(--nav-h)] border-b bg-[var(--overlay)] backdrop-blur-xl">
      <nav className="mx-auto flex h-full max-w-[1400px] items-center gap-6 px-4 sm:px-6" aria-label="Main">
        <Link href="/" className="rounded-md" aria-label="SandboxForge home">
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
        <div className="ml-auto flex items-center gap-1.5">
          <button
            type="button"
            onClick={openCommandPalette}
            className="border-border bg-surface text-fg-subtle hover:border-border-strong hover:text-fg-muted hidden h-8 items-center gap-2 rounded-md border px-2.5 text-[13px] transition-colors sm:flex"
            aria-keyshortcuts="Control+K"
          >
            <Command className="size-3.5" />
            <span>Search problems…</span>
            <span className="kbd ml-3">Ctrl K</span>
          </button>
          <ThemeToggle />
          {/* fixed-width, right-aligned slot: swapping skeleton -> buttons/avatar never shifts layout (CLS) */}
          <div className="flex w-[176px] items-center justify-end gap-1.5">
            {loading ? (
              <div className="skeleton h-8 w-[176px]" />
            ) : user ? (
              <div className="relative" ref={menuRef}>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setMenu((v) => !v)}
                  aria-expanded={menu}
                  aria-haspopup="menu"
                >
                  <span className="bg-accent-gradient grid size-6 place-items-center rounded-full text-[11px] font-semibold text-white uppercase">
                    {user.username[0]}
                  </span>
                  <span className="hidden sm:inline">{user.username}</span>
                </Button>
                <AnimatePresence>
                  {menu && (
                    <m.div
                      role="menu"
                      initial={{ opacity: 0, y: -6, scale: 0.97 }}
                      animate={{ opacity: 1, y: 0, scale: 1 }}
                      exit={{ opacity: 0, y: -6, scale: 0.97 }}
                      transition={{ duration: 0.16 }}
                      className="glass bg-bg-elevated absolute right-0 mt-2 w-48 origin-top-right rounded-xl p-1 shadow-lg"
                    >
                      <MenuItem href={`/u/${user.username}`} icon={<UserIcon />} onClick={() => setMenu(false)}>
                        Profile
                      </MenuItem>
                      <MenuItem href="/submissions" icon={<Command />} onClick={() => setMenu(false)}>
                        My submissions
                      </MenuItem>
                      {user.role === "admin" && (
                        <MenuItem href="/admin" icon={<Shield />} onClick={() => setMenu(false)}>
                          Admin
                        </MenuItem>
                      )}
                      <button
                        role="menuitem"
                        onClick={async () => {
                          setMenu(false);
                          await logout();
                          router.push("/");
                        }}
                        className="text-fg-muted hover:bg-surface-2 hover:text-fg flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-sm [&_svg]:size-4"
                      >
                        <LogOut /> Sign out
                      </button>
                    </m.div>
                  )}
                </AnimatePresence>
              </div>
            ) : (
              <>
                <Button asChild variant="ghost" size="sm">
                  <Link href="/login">Sign in</Link>
                </Button>
                <Button asChild variant="primary" size="sm">
                  <Link href="/signup">Get started</Link>
                </Button>
              </>
            )}
          </div>
        </div>
      </nav>
    </header>
  );
}

function MenuItem({
  href,
  icon,
  children,
  onClick,
}: {
  href: string;
  icon: React.ReactNode;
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
