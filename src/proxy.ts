import { NextResponse, type NextRequest } from "next/server";

// Issues the signed anonymous workspace cookie (nova_ws = "<uuid>.<hmac-sha256 hex>").
// Next 16 renamed middleware.ts → proxy.ts.
const COOKIE = "nova_ws";
const MAX_AGE = 60 * 60 * 24 * 30;

async function hmac(value: string): Promise<string> {
  const secret = process.env.APP_SECRET || "dev-secret-change-me";
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(value));
  return Array.from(new Uint8Array(sig))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

async function valid(cookie: string | undefined): Promise<boolean> {
  if (!cookie || !cookie.includes(".")) return false;
  const idx = cookie.lastIndexOf(".");
  const id = cookie.slice(0, idx);
  const sig = cookie.slice(idx + 1);
  if (!/^[0-9a-f-]{36}$/.test(id)) return false;
  return (await hmac(id)) === sig;
}

export async function proxy(request: NextRequest) {
  const current = request.cookies.get(COOKIE)?.value;
  if (await valid(current)) return NextResponse.next();
  const id = crypto.randomUUID();
  const value = `${id}.${await hmac(id)}`;
  // forward the new cookie to this same request (so /api/py sees it) and set it on the response
  const headers = new Headers(request.headers);
  const others = (request.headers.get("cookie") || "")
    .split(";")
    .map((c) => c.trim())
    .filter((c) => c && !c.startsWith(`${COOKIE}=`));
  headers.set("cookie", [...others, `${COOKIE}=${value}`].join("; "));
  const res = NextResponse.next({ request: { headers } });
  res.cookies.set(COOKIE, value, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    maxAge: MAX_AGE,
    path: "/",
  });
  return res;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|icon.svg|robots.txt).*)"],
};
