"use client";
import { useRef, useState } from "react";
import { ApiError, post } from "@/lib/api";
import type { Dataset } from "@/lib/api-types";
import { Button } from "../ui/Button";

export const MAX_MB = 25;
export const MAX_FILES = 5;
const ACCEPT = [".csv", ".xlsx", ".parquet"];

export function validateFiles(files: File[], maxMb = MAX_MB): string | null {
  if (!files.length) return "Choose at least one file.";
  if (files.length > MAX_FILES) return `At most ${MAX_FILES} files per dataset (one table each).`;
  for (const f of files) {
    const ext = f.name.slice(f.name.lastIndexOf(".")).toLowerCase();
    if (!ACCEPT.includes(ext)) return `${f.name}: only CSV, XLSX or Parquet files are supported.`;
    if (f.size > maxMb * 1024 * 1024) return `${f.name} is ${(f.size / 1048576).toFixed(1)} MB — the limit is ${maxMb} MB per file.`;
    if (f.size === 0) return `${f.name} is empty.`;
  }
  return null;
}

type Uploaded = { blob_url: string; filename: string; size: number };

async function uploadOne(file: File, onProgress: (pct: number) => void): Promise<Uploaded> {
  // 1) Vercel Blob client upload (browser → Blob directly, bypasses the 4.5 MB function limit)
  try {
    const { upload } = await import("@vercel/blob/client");
    const blob = await upload(file.name, file, {
      // Private store: files are only readable with the store token, which only the backend holds.
      access: "private",
      handleUploadUrl: "/api/blob/upload",
      onUploadProgress: (e) => onProgress(Math.round(e.percentage)),
    });
    return { blob_url: blob.url, filename: file.name, size: file.size };
  } catch (err) {
    // 2) Local dev without a Blob token: upload straight to the backend (ALLOW_LOCAL_UPLOADS=1 only)
    const form = new FormData();
    form.append("file", file);
    const res = await fetch("/api/py/datasets/local-upload", { method: "POST", body: form });
    if (res.ok) {
      onProgress(100);
      return res.json();
    }
    const msg = err instanceof Error ? err.message : "Upload failed.";
    throw new ApiError("UPLOAD_INVALID", `Upload failed: ${msg}`, "Uploads need Vercel Blob (BLOB_READ_WRITE_TOKEN). Locally, set ALLOW_LOCAL_UPLOADS=1 in .env.local.");
  }
}

export function UploadDropzone({ onDone }: { onDone: (ds: Dataset) => void }) {
  const [files, setFiles] = useState<File[]>([]);
  const [name, setName] = useState("");
  const [progress, setProgress] = useState<Record<string, number>>({});
  const [phase, setPhase] = useState<"idle" | "uploading" | "profiling">("idle");
  const [error, setError] = useState<{ message: string; hint?: string } | null>(null);
  const [drag, setDrag] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const pick = (list: FileList | null) => {
    const arr = Array.from(list ?? []);
    setError(null);
    const v = validateFiles(arr);
    if (v) setError({ message: v });
    setFiles(arr);
    if (!name && arr[0]) setName(arr[0].name.replace(/\.[^.]+$/, ""));
  };

  const start = async () => {
    const v = validateFiles(files);
    if (v) return setError({ message: v });
    setError(null);
    setPhase("uploading");
    try {
      const uploaded: Uploaded[] = [];
      for (const f of files) uploaded.push(await uploadOne(f, (p) => setProgress((s) => ({ ...s, [f.name]: p }))));
      setPhase("profiling");
      const res = await post<{ dataset: Dataset }>("/datasets", { name: name || files[0].name, files: uploaded });
      onDone(res.dataset);
      setFiles([]);
      setProgress({});
    } catch (e) {
      const err = e as ApiError;
      setError({ message: err.message, hint: err.hint });
    } finally {
      setPhase("idle");
    }
  };

  return (
    <div className="space-y-3">
      <p className="rounded-[10px] border border-warning/50 p-3 text-xs text-muted">
        <span className="font-semibold text-warning">Privacy: </span>
        Files are deleted after 24 hours. Free AI providers may use prompts to improve their models — don&apos;t upload confidential or personal data. Masked and blocked columns are never sent to the AI.
      </p>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          pick(e.dataTransfer.files);
        }}
        className={`flex flex-col items-center gap-2 rounded-[14px] border-2 border-dashed p-6 text-center ${drag ? "border-primary bg-surface-2" : "border-border"}`}
      >
        <p className="text-sm font-medium">Drop CSV, XLSX or Parquet files here</p>
        <p className="text-xs text-muted">
          Up to {MAX_FILES} files, {MAX_MB} MB each — each file becomes one table.
        </p>
        <Button type="button" variant="secondary" size="sm" onClick={() => input.current?.click()}>
          Choose files
        </Button>
        <input ref={input} type="file" multiple accept={ACCEPT.join(",")} className="sr-only" aria-label="Choose files to upload" onChange={(e) => pick(e.target.files)} />
      </div>
      {files.length > 0 && (
        <ul className="space-y-1 text-sm">
          {files.map((f) => (
            <li key={f.name} className="flex items-center gap-2">
              <span className="truncate font-mono text-xs">{f.name}</span>
              <span className="text-xs text-muted">{(f.size / 1048576).toFixed(1)} MB</span>
              {progress[f.name] != null && (
                <progress className="ml-auto h-2 w-24" max={100} value={progress[f.name]} aria-label={`${f.name} upload progress`} />
              )}
            </li>
          ))}
        </ul>
      )}
      <div>
        <label htmlFor="ds-name" className="mb-1 block text-xs text-muted">
          Dataset name
        </label>
        <input id="ds-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} className="h-11 w-full rounded-[10px] border border-border bg-surface-2 px-3 text-sm" />
      </div>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error.message} {error.hint && <span className="block text-muted">{error.hint}</span>}
        </p>
      )}
      <Button type="button" onClick={start} disabled={phase !== "idle" || !files.length} className="w-full">
        {phase === "uploading" ? "Uploading…" : phase === "profiling" ? "Profiling & detecting PII…" : "Upload & profile"}
      </Button>
    </div>
  );
}
