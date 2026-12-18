import { handleUpload, type HandleUploadBody } from "@vercel/blob/client";
import { NextResponse } from "next/server";

const MAX_MB = Number(process.env.MAX_UPLOAD_MB || 25);
const ALLOWED = [
  "text/csv",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "application/octet-stream",
  "application/vnd.apache.parquet",
  "application/vnd.ms-excel",
  "text/plain",
];

/** Issues short-lived client-upload tokens for Vercel Blob (browser → Blob directly). */
export async function POST(request: Request): Promise<NextResponse> {
  if (!process.env.BLOB_READ_WRITE_TOKEN) {
    return NextResponse.json({ error: { code: "UPLOAD_INVALID", message: "Uploads are not configured (missing BLOB_READ_WRITE_TOKEN)." } }, { status: 503 });
  }
  const workspace = request.headers.get("cookie")?.match(/nova_ws=([^;]+)/)?.[1];
  if (!workspace) return NextResponse.json({ error: { code: "UNAUTHORIZED", message: "Missing workspace." } }, { status: 401 });
  const body = (await request.json()) as HandleUploadBody;
  try {
    const json = await handleUpload({
      body,
      request,
      onBeforeGenerateToken: async (pathname) => {
        if (!/\.(csv|xlsx|parquet)$/i.test(pathname)) throw new Error("Only CSV, XLSX or Parquet files are allowed.");
        return {
          allowedContentTypes: ALLOWED,
          maximumSizeInBytes: MAX_MB * 1024 * 1024,
          addRandomSuffix: true,
          tokenPayload: JSON.stringify({ ws: workspace.split(".")[0] }),
        };
      },
      onUploadCompleted: async () => {
        // Dataset registration happens via POST /api/py/datasets from the browser.
      },
    });
    return NextResponse.json(json);
  } catch (e) {
    return NextResponse.json({ error: { code: "UPLOAD_INVALID", message: (e as Error).message } }, { status: 400 });
  }
}
