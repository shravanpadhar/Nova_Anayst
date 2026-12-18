"use client";
import { useEffect, useRef, useState } from "react";
import { ApiError, post } from "@/lib/api";
import { Button } from "../ui/Button";

export function ShareDialog({ kind, id, onClose }: { kind: "report" | "dashboard"; id: string; onClose: () => void }) {
  const [url, setUrl] = useState<string | null>(null);
  const [expires, setExpires] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
    post<{ url: string; token: string; expires_at: string }>("/share", kind === "report" ? { kind, run_id: id } : { kind, dashboard_id: id })
      .then((r) => {
        setUrl(`${window.location.origin}/share/${r.token}`);
        setExpires(new Date(r.expires_at).toLocaleDateString());
      })
      .catch((e: ApiError) => setError(e.message));
  }, [kind, id]);
  return (
    <dialog ref={ref} onClose={onClose} className="card m-auto w-[min(92vw,480px)] p-5 text-text backdrop:bg-black/60" aria-labelledby="share-title">
      <h2 id="share-title" className="text-lg font-semibold">
        Share a read-only snapshot
      </h2>
      <p className="mt-1 text-sm text-muted">Anyone with the link sees a frozen copy of this {kind}. No data reload, no AI calls, no editing.</p>
      {error && <p className="mt-3 text-sm text-danger">{error}</p>}
      {!url && !error && <p className="pulse mt-3 text-sm text-muted">Creating link…</p>}
      {url && (
        <div className="mt-3 space-y-2">
          <label htmlFor="share-url" className="sr-only">
            Share link
          </label>
          <input id="share-url" readOnly value={url} className="w-full rounded-[10px] border border-border bg-surface-2 px-3 py-2 font-mono text-xs" onFocus={(e) => e.target.select()} />
          <p className="text-xs text-muted">Expires on {expires}.</p>
        </div>
      )}
      <div className="mt-4 flex justify-end gap-2">
        <Button variant="ghost" onClick={() => ref.current?.close()}>
          Close
        </Button>
        <Button
          disabled={!url}
          onClick={async () => {
            if (url) await navigator.clipboard?.writeText(url);
            setCopied(true);
          }}
        >
          {copied ? "Copied ✓" : "Copy link"}
        </Button>
      </div>
    </dialog>
  );
}
