import { del, list } from "@vercel/blob";
import { NextResponse } from "next/server";

export const maxDuration = 60;

/** Daily cron: delete uploads older than 24 h, then ask the backend to expire datasets and old runs. */
export async function GET(request: Request) {
  const secret = process.env.CRON_SECRET;
  if (!secret || request.headers.get("authorization") !== `Bearer ${secret}`) {
    return NextResponse.json({ error: { code: "UNAUTHORIZED", message: "Bad cron secret." } }, { status: 401 });
  }
  let deleted = 0;
  if (process.env.BLOB_READ_WRITE_TOKEN) {
    const cutoff = Date.now() - 24 * 3600 * 1000;
    let cursor: string | undefined;
    do {
      const page = await list({ cursor, limit: 1000 });
      const old = page.blobs.filter((b) => new Date(b.uploadedAt).getTime() < cutoff).map((b) => b.url);
      if (old.length) {
        await del(old);
        deleted += old.length;
      }
      cursor = page.hasMore ? page.cursor : undefined;
    } while (cursor);
  }
  const origin = new URL(request.url).origin;
  const res = await fetch(`${origin}/api/py/cron/cleanup`, { method: "POST", headers: { authorization: `Bearer ${secret}` } }).catch(() => null);
  const backend = res && res.ok ? await res.json() : { error: res ? res.status : "unreachable" };
  return NextResponse.json({ blobs_deleted: deleted, backend });
}
