import type { Metadata, Viewport } from "next";
import { Geist, JetBrains_Mono } from "next/font/google";
import { headers } from "next/headers";
import "./globals.css";
import { Providers } from "@/components/providers";
import { Navbar } from "@/components/layout/navbar";
import { Background } from "@/components/layout/background";

// UI font: preloaded, "optional" so a late font never swaps in and rewraps the hero (CLS);
// next/font's size-adjusted fallback is used for that page view instead.
const sans = Geist({ subsets: ["latin"], variable: "--font-geist-sans", display: "optional" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-jetbrains", display: "swap" });

export const metadata: Metadata = {
  title: { default: "SandboxForge — run untrusted code, beautifully", template: "%s · SandboxForge" },
  description:
    "An online judge with a hardened container sandbox, queue-based scaling and live verdicts. Solve problems in Python, C++, Java and JavaScript.",
  icons: { icon: "/icon.svg" },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#06060a" },
    { media: "(prefers-color-scheme: light)", color: "#fbfbfd" },
  ],
};

// Runs before paint so there is never a flash of the wrong theme.
const THEME_SCRIPT = `(function(){try{var t=localStorage.getItem('sf-theme');if(!t){t=matchMedia('(prefers-color-scheme: light)').matches?'light':'dark'}document.documentElement.classList.add(t)}catch(e){document.documentElement.classList.add('dark')}})()`;

export default async function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const nonce = (await headers()).get("x-nonce") ?? undefined;
  return (
    <html lang="en" suppressHydrationWarning className={`${sans.variable} ${mono.variable}`}>
      <head>
        {/* browsers hide nonce attributes from the DOM, hence suppressHydrationWarning */}
        <script nonce={nonce} suppressHydrationWarning dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>
        <a
          href="#main"
          className="sr-only z-[100] rounded-md bg-bg-elevated px-3 py-2 focus:not-sr-only focus:fixed focus:left-4 focus:top-3"
        >
          Skip to content
        </a>
        <Providers>
          <Background />
          <Navbar />
          <main id="main" className="relative z-10 pt-[var(--nav-h)]">
            {children}
          </main>
        </Providers>
      </body>
    </html>
  );
}
