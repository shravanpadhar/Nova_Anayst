// Bring-your-own Gemini key: stored only in this browser (localStorage), sent only to same-origin /api/py/*.
const KEY = "nova.byok.gemini";

export function getByok(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(KEY);
  } catch {
    return null;
  }
}
export function setByok(value: string): void {
  window.localStorage.setItem(KEY, value.trim());
  window.dispatchEvent(new Event("nova:byok"));
}
export function clearByok(): void {
  window.localStorage.removeItem(KEY);
  window.dispatchEvent(new Event("nova:byok"));
}
export function maskKey(k: string): string {
  return k.length <= 8 ? "••••" : `${k.slice(0, 4)}…${k.slice(-4)}`;
}
