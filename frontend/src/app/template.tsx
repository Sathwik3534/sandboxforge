/**
 * Re-mounts on every navigation: a short fade/rise page transition.
 * Pure CSS (not Framer Motion) so it starts at first paint instead of waiting
 * for hydration - keeps Largest Contentful Paint fast on the landing page.
 */
export default function Template({ children }: { children: React.ReactNode }) {
  return <div className="animate-page-in">{children}</div>;
}
