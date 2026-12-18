import { describe, expect, it } from "vitest";
import { parseBlock, SSEParser } from "./sse";

describe("SSEParser", () => {
  it("parses events split across arbitrary chunk boundaries", () => {
    const stream = 'event: run_started\ndata: {"run_id":"r1","question":"q","cached":false}\n\n: ping\n\nevent: done\ndata: {"status":"done","run_id":"r1"}\n\n';
    for (const size of [1, 3, 7, 50]) {
      const p = new SSEParser();
      const out = [];
      for (let i = 0; i < stream.length; i += size) out.push(...p.feed(stream.slice(i, i + size)));
      expect(out.map((e) => e.event)).toEqual(["run_started", "done"]);
    }
  });

  it("handles CRLF and multi-line data", () => {
    const p = new SSEParser();
    const out = p.feed('event: plan\r\ndata: {"steps":\r\ndata: []}\r\n\r\n');
    expect(out).toHaveLength(1);
    expect(out[0]).toEqual({ event: "plan", data: { steps: [] } });
  });

  it("ignores comments and malformed JSON", () => {
    expect(parseBlock(": ping")).toBeNull();
    expect(parseBlock("event: x\ndata: {not json")).toBeNull();
  });
});
