"use client";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, get, post, put } from "@/lib/api";
import type { Dashboard } from "@/lib/api-types";
import { DashboardGrid } from "@/components/dashboard/DashboardGrid";
import { ShareDialog } from "@/components/dashboard/ShareDialog";
import { ModelStatusBadge } from "@/components/layout/ModelStatusBadge";
import { TopBar } from "@/components/layout/TopBar";
import { Button } from "@/components/ui/Button";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toaster";

export function DashboardEditor({ datasetId }: { datasetId: string }) {
  const [dash, setDash] = useState<Dashboard | null | undefined>(undefined);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const [edit, setEdit] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [phone, setPhone] = useState(false);
  const toast = useToast();
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const mq = window.matchMedia("(max-width: 767px)");
    setPhone(mq.matches);
    const on = () => setPhone(mq.matches);
    mq.addEventListener?.("change", on);
    return () => mq.removeEventListener?.("change", on);
  }, []);

  const load = useCallback(() => {
    setError(null);
    get<{ dashboard: Dashboard | null }>(`/datasets/${datasetId}/dashboards/latest`)
      .then((r) => setDash(r.dashboard))
      .catch(setError);
  }, [datasetId]);
  useEffect(load, [load]);

  const generate = async () => {
    setBusy(true);
    setError(null);
    try {
      setDash(await post<Dashboard>(`/datasets/${datasetId}/dashboards`));
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(false);
    }
  };

  const save = (next: Dashboard) => {
    setDash(next);
    if (saveTimer.current) clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(async () => {
      try {
        await put(`/dashboards/${next.id}`, { title: next.title, layout: next.layout, tiles: next.tiles });
      } catch (e) {
        toast((e as ApiError).message, "error");
      }
    }, 600);
  };

  return (
    <div className="min-h-dvh pb-10">
      <TopBar right={<ModelStatusBadge />} />
      <main id="main" className="mx-auto max-w-[1600px] px-4 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <Link href={`/app?ds=${datasetId}`} className="text-sm text-muted hover:text-text">
            ← Workspace
          </Link>
          {dash ? (
            edit ? (
              <>
                <label htmlFor="dash-title" className="sr-only">
                  Dashboard title
                </label>
                <input id="dash-title" value={dash.title} onChange={(e) => save({ ...dash, title: e.target.value })} className="h-10 rounded-[10px] border border-border bg-surface-2 px-3 text-lg font-semibold" />
              </>
            ) : (
              <h1 className="text-xl font-semibold">{dash.title}</h1>
            )
          ) : (
            <h1 className="text-xl font-semibold">Dashboard</h1>
          )}
          <div className="ml-auto flex flex-wrap gap-2">
            {dash && !phone && (
              <Button variant="secondary" size="sm" onClick={() => setEdit((e) => !e)} aria-pressed={edit}>
                {edit ? "Done editing" : "Edit"}
              </Button>
            )}
            {dash && (
              <Button variant="secondary" size="sm" onClick={() => setSharing(true)}>
                Share
              </Button>
            )}
            <Button size="sm" onClick={generate} disabled={busy}>
              {busy ? "Generating…" : dash ? "Regenerate" : "Generate dashboard"}
            </Button>
          </div>
        </div>
        {phone && dash && <p className="mb-3 text-xs text-muted">Editing is available on larger screens; this is a view-only layout.</p>}
        {error && <ErrorState code={error.code} message={error.message} hint={error.hint} onRetry={load} />}
        {dash === undefined && !error && (
          <div className="grid grid-cols-4 gap-3">
            {Array.from({ length: 8 }).map((_, i) => (
              <Skeleton key={i} className={i < 4 ? "h-28" : "col-span-2 h-64"} />
            ))}
          </div>
        )}
        {dash === null && !busy && (
          <EmptyState title="Generate a dashboard from this dataset" body="One click builds 6-8 tiles (KPIs + charts) from governed queries. You can then drag, resize, rename, change chart types and share.">
            <Button onClick={generate}>Generate dashboard</Button>
          </EmptyState>
        )}
        {busy && !dash && (
          <div className="grid grid-cols-4 gap-3">
            {Array.from({ length: 8 }).map((_, i) => (
              <Skeleton key={i} className={i < 4 ? "h-28" : "col-span-2 h-64"} />
            ))}
          </div>
        )}
        {dash && (
          <DashboardGrid
            tiles={dash.tiles}
            layout={dash.layout}
            editable={edit && !phone}
            onLayout={(layout) => edit && save({ ...dash, layout })}
            onTiles={(tiles) => save({ ...dash, tiles })}
          />
        )}
      </main>
      {sharing && dash && <ShareDialog kind="dashboard" id={dash.id} onClose={() => setSharing(false)} />}
    </div>
  );
}
