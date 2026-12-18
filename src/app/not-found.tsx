import Link from "next/link";

export default function NotFound() {
  return (
    <main id="main" className="mx-auto flex min-h-dvh max-w-lg flex-col items-center justify-center gap-4 p-6 text-center">
      <h1 className="text-2xl font-semibold">Page not found</h1>
      <p className="text-muted">That page doesn&apos;t exist (or the link expired).</p>
      <Link href="/app?ds=demo" className="rounded-[10px] bg-primary px-4 py-2 text-primary-fg">
        Try the demo
      </Link>
    </main>
  );
}
