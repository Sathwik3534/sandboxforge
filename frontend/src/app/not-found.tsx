import Link from "next/link";

export default function NotFound() {
  return (
    <div className="grid min-h-[70vh] place-items-center px-6 text-center">
      <div>
        <p className="text-gradient font-mono text-7xl font-semibold">404</p>
        <h1 className="mt-4 text-xl font-semibold">This page escaped the sandbox.</h1>
        <p className="mt-2 text-sm text-fg-muted">We contained it. It is gone now.</p>
        <Link href="/problems" className="mt-6 inline-block text-accent hover:underline">
          Back to problems
        </Link>
      </div>
    </div>
  );
}
