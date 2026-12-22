import type { Metadata, Viewport } from "next";
import { JetBrains_Mono, Michroma } from "next/font/google";
import { headers } from "next/headers";
import "./globals.css";
import { Providers } from "@/components/providers";
import { Navbar } from "@/components/layout/navbar";

// System monospace shares JetBrains Mono's 0.6em advance, so the swap does not rewrap text (CLS)
const mono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-jetbrains",
  display: "swap",
  adjustFontFallback: false,
  fallback: ["Consolas", "Courier New", "monospace"],
});

const display = Michroma({ weight: "400", subsets: ["latin"], variable: "--font-michroma", display: "swap" });

export const metadata: Metadata = {
  title: { default: "SandboxForge // hostile until proven correct", template: "%s · SandboxForge" },
  description:
    "Your code, sealed in a container with no network, no privileges and a hard clock. It survives every hidden test or it dies on record.",
  icons: { icon: "/icon.svg" },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#03060c" },
    { media: "(prefers-color-scheme: light)", color: "#dde6ec" },
  ],
};

// Runs before paint so there is never a flash of the wrong theme.
const THEME_SCRIPT = `(function(){try{var t=localStorage.getItem('sf-theme');if(!t){t=matchMedia('(prefers-color-scheme: light)').matches?'light':'dark'}document.documentElement.classList.add(t)}catch(e){document.documentElement.classList.add('dark')}})()`;

export default async function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const nonce = (await headers()).get("x-nonce") ?? undefined;
  return (
    <html lang="en" suppressHydrationWarning className={`${mono.variable} ${display.variable}`}>
      <head>
        {/* browsers hide nonce attributes from the DOM, hence suppressHydrationWarning */}
        <script nonce={nonce} suppressHydrationWarning dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>
        <a
          href="#main"
          className="bg-bg-elevated sr-only z-[100] rounded-md px-3 py-2 focus:not-sr-only focus:fixed focus:top-3 focus:left-4"
        >
          Skip to content
        </a>
        <Providers>
          <Navbar />
          <main id="main" className="relative z-10 pt-[var(--nav-h)]">
            {children}
          </main>
        </Providers>
      </body>
    </html>
  );
}
