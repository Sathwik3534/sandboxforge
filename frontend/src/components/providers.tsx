"use client";

import { LazyMotion, MotionConfig } from "framer-motion";
import { Toaster } from "sonner";
import { AuthProvider } from "@/components/auth-provider";
import { ThemeProvider, useTheme } from "@/components/theme-provider";
import { CommandPalette } from "@/components/command-palette";

// Motion features are code-split: the landing page paints before they load.
const loadFeatures = () => import("@/lib/motion-features").then((m) => m.default);

function ThemedToaster() {
  const { theme } = useTheme();
  return (
    <Toaster
      theme={theme}
      position="bottom-right"
      toastOptions={{
        classNames: {
          toast: "!glass !rounded-xl !border-border !text-fg !shadow-lg",
          description: "!text-fg-muted",
        },
      }}
    />
  );
}

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider>
      <MotionConfig reducedMotion="user">
        <LazyMotion features={loadFeatures} strict>
          <AuthProvider>
            {children}
            <CommandPalette />
            <ThemedToaster />
          </AuthProvider>
        </LazyMotion>
      </MotionConfig>
    </ThemeProvider>
  );
}
