"use client";

import { m, useAnimationControls } from "framer-motion";
import { ArrowRight, Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { Logo } from "@/components/layout/navbar";
import { Button } from "@/components/ui/button";
import { Card, Input } from "@/components/ui/primitives";
import { ApiError } from "@/lib/api";
import { fadeUp, shake, stagger } from "@/lib/motion";

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const { login, signup } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Shake via animation controls (re-keying would remount the form and wipe its fields)
  const shakeControls = useAnimationControls();

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      if (mode === "login") await login(String(f.get("login")), String(f.get("password")));
      else await signup(String(f.get("email")), String(f.get("username")), String(f.get("password")));
      const next = params.get("next");
      // Resolve it like the browser will: "/\\evil.com" and "//evil.com" both leave the site.
      const local = next?.startsWith("/") && new URL(next, location.origin).origin === location.origin;
      router.push(next && local ? next : "/problems");
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.status === 422
            ? "Please check the fields: usernames are 3-32 letters, digits or _, passwords at least 8 characters."
            : err.message
          : "Network error";
      setError(msg);
      void shakeControls.start(shake);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-[calc(100dvh-var(--nav-h))] place-items-center px-4 py-12">
      <m.div variants={stagger(0.06)} initial="hidden" animate="show" className="w-full max-w-[400px]">
        <m.div variants={fadeUp} className="mb-6 flex flex-col items-center text-center">
          <Logo className="text-lg" />
          <h1 className="mt-6 text-2xl font-semibold tracking-tight">
            {mode === "login" ? "Identify" : "Register operator"}
          </h1>
          <p className="mt-1.5 text-sm text-fg-muted">
            {mode === "login" ? "Your log is waiting." : "No code runs without a name on it."}
          </p>
        </m.div>
        <m.div variants={fadeUp}>
          <m.div animate={shakeControls}>
            <Card className="p-6">
              <form onSubmit={onSubmit} className="space-y-4" noValidate>
                {mode === "signup" && (
                  <>
                    <Input id="email" name="email" type="email" label="Email" autoComplete="email" required placeholder="ada@example.com" />
                    <Input id="username" name="username" label="Username" autoComplete="username" required pattern="[A-Za-z0-9_]{3,32}" placeholder="ada_lovelace" />
                  </>
                )}
                {mode === "login" && (
                  <Input id="login" name="login" label="Email or username" autoComplete="username" required placeholder="ada_lovelace" />
                )}
                <Input
                  id="password"
                  name="password"
                  type="password"
                  label="Password"
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                  required
                  minLength={mode === "signup" ? 8 : 1}
                  placeholder="••••••••"
                />
                {error && (
                  <m.p
                    role="alert"
                    initial={{ opacity: 0, y: -4 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="rounded-lg border border-danger/30 bg-danger-soft px-3 py-2 text-[13px] text-danger"
                  >
                    {error}
                  </m.p>
                )}
                <Button type="submit" variant="primary" className="w-full" disabled={busy} data-testid="auth-submit">
                  {busy ? <Loader2 className="animate-spin" /> : null}
                  {mode === "login" ? "Sign in" : "Create account"}
                  {!busy && <ArrowRight />}
                </Button>
              </form>
            </Card>
          </m.div>
        </m.div>
        <m.p variants={fadeUp} className="mt-5 text-center text-sm text-fg-muted">
          {mode === "login" ? (
            <>
              New here?{" "}
              <Link className="text-accent hover:underline" href="/signup">
                Create an account
              </Link>
            </>
          ) : (
            <>
              Already have an account?{" "}
              <Link className="text-accent hover:underline" href="/login">
                Sign in
              </Link>
            </>
          )}
        </m.p>
      </m.div>
    </div>
  );
}
