import type { AgentEvent } from "./api-types";
import { API, apiHeaders, toApiError } from "./api";

/** Incremental SSE parser: handles events split across chunks, CRLF, comments (": ping") and multi-line data. */
export class SSEParser {
  private buffer = "";

  feed(chunk: string): AgentEvent[] {
    this.buffer += chunk.replace(/\r\n/g, "\n");
    const out: AgentEvent[] = [];
    let idx: number;
    while ((idx = this.buffer.indexOf("\n\n")) >= 0) {
      const block = this.buffer.slice(0, idx);
      this.buffer = this.buffer.slice(idx + 2);
      const ev = parseBlock(block);
      if (ev) out.push(ev);
    }
    return out;
  }
}

export function parseBlock(block: string): AgentEvent | null {
  let event = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (!line || line.startsWith(":")) continue;
    const colon = line.indexOf(":");
    const field = colon < 0 ? line : line.slice(0, colon);
    const value = colon < 0 ? "" : line.slice(colon + 1).replace(/^ /, "");
    if (field === "event") event = value;
    else if (field === "data") data.push(value);
  }
  if (!data.length) return null;
  try {
    return { event, data: JSON.parse(data.join("\n")) } as AgentEvent;
  } catch {
    return null;
  }
}

/** POST a question and stream agent events (EventSource can't POST, so fetch + ReadableStream). */
export async function streamAsk(
  datasetId: string,
  question: string,
  onEvent: (e: AgentEvent) => void,
  signal?: AbortSignal,
  opts: { noCache?: boolean } = {},
): Promise<void> {
  const res = await fetch(`${API}/datasets/${datasetId}/ask`, {
    method: "POST",
    headers: apiHeaders({ "content-type": "application/json", accept: "text/event-stream" }),
    body: JSON.stringify({ question, no_cache: !!opts.noCache }),
    signal,
    credentials: "same-origin",
  });
  if (!res.ok || !res.body) throw await toApiError(res);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  const parser = new SSEParser();
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    for (const ev of parser.feed(decoder.decode(value, { stream: true }))) onEvent(ev);
  }
  for (const ev of parser.feed("\n\n")) onEvent(ev);
}
