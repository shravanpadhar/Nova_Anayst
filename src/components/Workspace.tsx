"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ApiError, del, get, put } from "@/lib/api";
import type { ChartSpec, Dashboard, Dataset } from "@/lib/api-types";
import { AskBox } from "./ask/AskBox";
import { ReportView } from "./ask/ReportView";
import { RunTimeline } from "./ask/RunTimeline";
import { SuggestedQuestions } from "./ask/SuggestedQuestions";
import { useAskRun } from "./ask/useAskRun";
import { AuditTable } from "./data/AuditTable";
import { CleaningPlan } from "./data/CleaningPlan";
import { DatasetPicker } from "./data/DatasetPicker";
import { MetricsEditor } from "./data/MetricsEditor";
import { PolicyEditor } from "./data/PolicyEditor";
import { ProfileTable, QualityScore } from "./data/ProfileTable";
import { SchemaTree } from "./data/SchemaTree";
import { UploadDropzone } from "./data/UploadDropzone";
import { ShareDialog } from "./dashboard/ShareDialog";
import { ExportMenu } from "./export/ExportMenu";
import { MobileTabBar, type MobileTab } from "./layout/MobileTabBar";
import { ModelStatusBadge } from "./layout/ModelStatusBadge";
import { TopBar } from "./layout/TopBar";
import { Button } from "./ui/Button";
import { EmptyState, ErrorState, Skeleton } from "./ui/States";
import { useToast } from "./ui/Toaster";
import type { Profile } from "@/lib/api-types";
import { useMediaQuery } from "@/lib/useMediaQuery";

const TABS = ["Ask", "Profile", "Clean", "Governance", "Metrics", "Audit"] as const;
type Tab = (typeof TABS)[number];

export function Workspace() {
  const params = useSearchParams();
  const router = useRouter();
  const toast = useToast();
  const [datasets, setDatasets] = useState<Dataset[] | null>(null);
  const [listError, setListError] = useState<ApiError | null>(null);
  const [dsId, setDsId] = useState<string | null>(params.get("ds") || "demo");
  const [detail, setDetail] = useState<Dataset | null>(null);
  const [tab, setTab] = useState<Tab>("Ask");
  const [mobile, setMobile] = useState<MobileTab>("ask");
  const [showUpload, setShowUpload] = useState(false);
  const [highlight, setHighlight] = useState<string | null>(null);
  const [traceOpen, setTraceOpen] = useState(false);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [profileError, setProfileError] = useState<ApiError | null>(null);
  const [sharing, setSharing] = useState(false);
  const [statusKey, setStatusKey] = useState(0);
  const [questionsLeft, setQuestionsLeft] = useState<number | null>(null);
  const { state, ask } = useAskRun(dsId);
  const wide = useMediaQuery("(min-width: 1280px)");
  const prefill = params.get("q") ?? "";

  const loadList = useCallback(() => {
    setListError(null);
    get<{ datasets: Dataset[] }>("/datasets")
      .then((r) => setDatasets(r.datasets))
      .catch(setListError);
  }, []);
  useEffect(loadList, [loadList]);

  useEffect(() => {
    if (!dsId) return;
    setDetail(null);
    setProfile(null);
    get<{ dataset: Dataset }>(`/datasets/${dsId}`)
      .then((r) => setDetail(r.dataset))
      .catch((e: ApiError) => {
        toast(e.message, "error");
        if (dsId !== "demo") setDsId("demo");
      });
  }, [dsId, toast]);

  useEffect(() => {
    if (tab !== "Profile" || !dsId || profile) return;
    setProfileError(null);
    get<Profile>(`/datasets/${dsId}/profile`).then(setProfile).catch(setProfileError);
  }, [tab, dsId, profile]);

  useEffect(() => {
    get<{ questions_left: number }>("/quota")
      .then((q) => setQuestionsLeft(q.questions_left))
      .catch(() => {});
  }, [statusKey]);

  useEffect(() => {
    if (state.status === "done" || state.status === "failed") setStatusKey((k) => k + 1);
  }, [state.status]);

  const onAsk = (q: string) => {
    setTab("Ask");
    setMobile("ask");
    setHighlight(null);
    ask(q);
  };

  const showStep = (stepId: string) => {
    setHighlight(stepId);
    setTraceOpen(true);
    setTimeout(() => document.getElementById(`step-${stepId}`)?.scrollIntoView({ behavior: "smooth", block: "center" }), 60);
  };

  const addToDashboard = async (spec: ChartSpec) => {
    if (!dsId || !spec.sql) {
      toast("This chart can't be added (no source query).", "error");
      return;
    }
    try {
      let { dashboard } = await get<{ dashboard: Dashboard | null }>(`/datasets/${dsId}/dashboards/latest`);
      if (!dashboard) {
        toast("Generate a dashboard first, then add charts to it.", "info");
        router.push(`/d/${dsId}/dashboard`);
        return;
      }
      const id = `t${Date.now().toString(36)}`;
      dashboard = await put<Dashboard>(`/dashboards/${dashboard.id}`, {
        title: dashboard.title,
        layout: [...dashboard.layout, { i: id, x: 0, y: 99, w: 6, h: 5 }],
        tiles: [...dashboard.tiles, { id, title: spec.title, type: spec.type, sql: spec.sql, chart_spec: spec }],
      });
      toast("Added to dashboard.", "success");
    } catch (e) {
      toast((e as ApiError).message, "error");
    }
  };

  const isDemo = detail?.source === "demo";
  const suggested = detail?.suggested_questions ?? datasets?.find((d) => (d.source === "demo" ? "demo" : d.id) === dsId)?.suggested_questions ?? [];

  const sidebar = (
    <div className="space-y-4">
      {listError ? (
        <ErrorState message={listError.message} hint={listError.hint} onRetry={loadList} />
      ) : (
        <DatasetPicker datasets={datasets} value={dsId} onChange={(id) => { setDsId(id); router.replace(`/app?ds=${id}`); }} />
      )}
      <div className="flex gap-2">
        <Button variant="secondary" size="sm" className="flex-1" onClick={() => setShowUpload((s) => !s)} aria-expanded={showUpload}>
          {showUpload ? "Close upload" : "+ Upload data"}
        </Button>
        {dsId && (
          <Link href={`/d/${dsId}/dashboard`} className="inline-flex h-9 flex-1 items-center justify-center rounded-[10px] border border-border bg-surface-2 text-sm hover:border-primary">
            Dashboard
          </Link>
        )}
      </div>
      {showUpload && (
        <UploadDropzone
          onDone={(ds) => {
            setShowUpload(false);
            loadList();
            setDsId(ds.id);
            router.replace(`/app?ds=${ds.id}`);
            toast(`${ds.name} is ready — PII was detected and masked automatically.`, "success");
          }}
        />
      )}
      {detail ? <SchemaTree tables={detail.tables} /> : <Skeleton className="h-60" />}
      {detail?.synthetic && (
        <p className="rounded-[10px] border border-border p-2 text-xs text-muted">
          Demo data is a synthetic Olist-shaped sample until the real Kaggle export is added to <code className="font-mono">data/demo/</code>.
        </p>
      )}
      {detail && detail.source === "upload" && (
        <Button
          size="sm"
          variant="ghost"
          className="w-full text-danger"
          onClick={async () => {
            if (!confirm(`Delete ${detail.name} now? This can't be undone.`)) return;
            await del(`/datasets/${detail.id}`).catch(() => {});
            setDsId("demo");
            loadList();
          }}
        >
          Delete this dataset
        </Button>
      )}
    </div>
  );

  const report = state.report ? (
    <ReportView
      report={state.report}
      charts={state.charts}
      onShowStep={showStep}
      onFollowUp={onAsk}
      onAddToDashboard={addToDashboard}
      actions={dsId && <ExportMenu runId={state.status === "done" ? state.runId : undefined} datasetId={dsId} steps={state.steps} report={state.report} question={state.question} onShare={() => setSharing(true)} />}
    />
  ) : null;

  const askTab = (
    <div className="space-y-4">
      {state.status === "idle" && (
        <div className="space-y-4">
          <div className="card p-5">
            <h1 className="text-xl font-semibold">Ask {detail?.name ?? "your data"} anything</h1>
            <p className="mt-1 text-sm text-muted">Nova plans an investigation, runs governed SQL, checks its own work and links every number back to the query that produced it.</p>
          </div>
          <SuggestedQuestions questions={suggested} onPick={onAsk} />
        </div>
      )}
      {state.error && (
        <ErrorState title="The analysis couldn't finish" code={state.error.code} message={state.error.message} hint={state.error.hint} requestId={state.error.requestId} onRetry={() => ask(state.question)}>
          {suggested[0] && (
            <Button size="sm" variant="secondary" onClick={() => onAsk(suggested[0])}>
              Use a cached demo question
            </Button>
          )}
          <Link href="/settings" className="inline-flex h-9 items-center rounded-[10px] border border-border px-3 text-sm hover:border-primary">
            Add your own key
          </Link>
        </ErrorState>
      )}
      {state.status !== "idle" && (
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.35fr)]">
          <div className="order-2 xl:order-1">
            {wide ? (
              <RunTimeline state={state} highlightStep={highlight} />
            ) : (
              <details className="card p-3" open={traceOpen || state.status === "running"} onToggle={(e) => setTraceOpen((e.target as HTMLDetailsElement).open)}>
                <summary className="min-h-11 cursor-pointer py-2 text-sm font-semibold">How I got this ({state.steps.length} steps)</summary>
                <RunTimeline state={state} highlightStep={highlight} />
              </details>
            )}
          </div>
          <div className="print-full order-1 space-y-4 xl:order-2">
            {state.question && <p className="text-sm text-muted">Q: {state.question}</p>}
            {report ?? (state.status === "running" ? (
              <div className="space-y-3" aria-hidden>
                <Skeleton className="h-8 w-3/4" />
                <Skeleton className="h-24" />
                <Skeleton className="h-64" />
              </div>
            ) : null)}
          </div>
        </div>
      )}
    </div>
  );

  const content: Record<Tab, React.ReactNode> = {
    Ask: askTab,
    Profile: profileError ? (
      <ErrorState code={profileError.code} message={profileError.message} hint={profileError.hint} onRetry={() => setProfile(null)} />
    ) : profile ? (
      <div className="space-y-4">
        <QualityScore quality={profile.quality} />
        <ProfileTable profile={profile} />
      </div>
    ) : (
      <div className="space-y-3">
        <Skeleton className="h-24" />
        <Skeleton className="h-80" />
      </div>
    ),
    Clean: dsId ? <CleaningPlan datasetId={dsId} readOnly={!!isDemo} onApplied={() => setProfile(null)} /> : null,
    Governance: dsId ? <PolicyEditor datasetId={dsId} readOnly={!!isDemo} onSaved={() => setProfile(null)} /> : null,
    Metrics: dsId ? <MetricsEditor datasetId={dsId} readOnly={!!isDemo} /> : null,
    Audit: <AuditTable runId={state.status === "done" ? state.runId : undefined} />,
  };

  const showAskBox = tab === "Ask";
  return (
    <div className="min-h-dvh pb-[calc(16rem+env(safe-area-inset-bottom))] md:pb-8">
      <TopBar right={<ModelStatusBadge lastProvider={state.lastProvider} refreshKey={statusKey} />} />
      <div className="mx-auto grid max-w-[1600px] gap-4 px-4 py-4 md:grid-cols-[280px_minmax(0,1fr)]">
        <aside aria-label="Dataset" className={`${mobile === "data" ? "block" : "hidden"} md:block`}>
          <div className="md:sticky md:top-18">{sidebar}</div>
        </aside>
        <main id="main" className={`${mobile === "data" ? "hidden md:block" : ""} min-w-0`}>
          <div role="tablist" aria-label="Workspace tabs" className="no-print mb-4 flex gap-1 overflow-x-auto border-b border-border">
            {TABS.map((t) => (
              <button
                key={t}
                role="tab"
                id={`tab-${t}`}
                aria-selected={tab === t}
                aria-controls={`panel-${t}`}
                onClick={() => {
                  setTab(t);
                  if (t !== "Ask") setMobile("more");
                }}
                className={`min-h-11 shrink-0 border-b-2 px-3 text-sm ${tab === t ? "border-primary text-text" : "border-transparent text-muted hover:text-text"}`}
              >
                {t}
              </button>
            ))}
          </div>
          {datasets && datasets.length === 0 && (
            <EmptyState title="No datasets yet — try the demo or upload a CSV">
              <Button onClick={() => setDsId("demo")}>Try the demo</Button>
              <Button variant="secondary" onClick={() => setShowUpload(true)}>
                Upload a CSV
              </Button>
            </EmptyState>
          )}
          <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
            {content[tab]}
          </div>
          {showAskBox && (
            <div className="no-print fixed inset-x-0 bottom-14 z-20 bg-bg/95 p-3 md:static md:mt-4 md:bg-transparent md:p-0" style={{ paddingBottom: "max(0.75rem, env(safe-area-inset-bottom))" }}>
              <AskBox onAsk={onAsk} running={state.status === "running"} initial={prefill} questionsLeft={questionsLeft} disabledReason={questionsLeft === 0 ? "Daily limit reached — resets at midnight UTC" : undefined} />
            </div>
          )}
        </main>
      </div>
      <MobileTabBar
        active={mobile}
        onChange={(t) => {
          setMobile(t);
          if (t === "ask") setTab("Ask");
          if (t === "dashboard" && dsId) router.push(`/d/${dsId}/dashboard`);
          if (t === "more" && tab === "Ask") setTab("Profile");
        }}
      />
      {sharing && state.runId && <ShareDialog kind="report" id={state.runId} onClose={() => setSharing(false)} />}
    </div>
  );
}
