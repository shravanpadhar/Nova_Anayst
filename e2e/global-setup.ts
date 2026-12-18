// The e2e tests run against `next dev`, which compiles each route on its first request. Open every route the tests
// visit once up front so the first click-through doesn't race a cold compile.
const ROUTES = ["/", "/app?ds=demo", "/about", "/settings", "/evals", "/d/demo/dashboard"];

export default async function globalSetup() {
  const base = process.env.E2E_BASE_URL ?? "http://localhost:3000";
  for (const route of ROUTES) {
    try {
      await fetch(base + route, { signal: AbortSignal.timeout(120_000) });
    } catch {
      // A route that fails to warm up will still be compiled on first use; the tests report any real failure.
    }
  }
}
