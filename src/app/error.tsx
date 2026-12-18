"use client";

export default function Error({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main id="main" className="mx-auto flex min-h-dvh max-w-lg flex-col items-center justify-center gap-4 p-6 text-center">
      <h1 className="text-2xl font-semibold">Something went wrong</h1>
      <p className="text-muted">The page hit an unexpected error. Try again — if it keeps happening, share the id below.</p>
      {error.digest && <p className="font-mono text-xs text-muted">request id: {error.digest}</p>}
      <button onClick={reset} className="rounded-[10px] bg-primary px-4 py-2 text-primary-fg">
        Try again
      </button>
    </main>
  );
}
