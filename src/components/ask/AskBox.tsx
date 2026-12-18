"use client";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Button } from "../ui/Button";
import { VoiceButton } from "./VoiceButton";

const noopSubscribe = () => () => {};

export function AskBox({
  onAsk,
  running,
  initial = "",
  questionsLeft,
  disabledReason,
}: {
  onAsk: (q: string) => void;
  running: boolean;
  initial?: string;
  questionsLeft?: number | null;
  disabledReason?: string;
}) {
  const [value, setValue] = useState(initial);
  const ref = useRef<HTMLTextAreaElement>(null);
  useEffect(() => setValue(initial), [initial]);
  // False in the server-rendered HTML, true once React has hydrated. Until then a click on Ask would do a native
  // form submit (a page reload), so the button stays disabled.
  const hydrated = useSyncExternalStore(noopSubscribe, () => true, () => false);
  const disabled = running || !!disabledReason;
  const submit = () => {
    if (!disabled && value.trim().length >= 3) onAsk(value.trim());
  };
  return (
    <form
      aria-label="Ask a question"
      className="card flex flex-col gap-2 p-2"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <label htmlFor="ask-input" className="sr-only">
        Ask a question about your data
      </label>
      <textarea
        id="ask-input"
        ref={ref}
        rows={2}
        value={value}
        maxLength={500}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            submit();
          }
        }}
        placeholder="Ask anything, e.g. “Which categories drive revenue?”"
        className="w-full resize-none rounded-[10px] bg-transparent px-3 py-2 text-base outline-none placeholder:text-muted"
      />
      <div className="flex items-center gap-2 px-1 pb-1">
        <VoiceButton
          disabled={disabled}
          onTranscript={(t, final) => {
            setValue(t);
            if (final) ref.current?.focus();
          }}
        />
        <span className="text-xs text-muted" aria-live="polite">
          {running ? "Analysing…" : disabledReason ? disabledReason : questionsLeft != null ? `${questionsLeft} questions left today · Enter to send` : "Enter to send · Shift+Enter for a new line"}
        </span>
        <Button type="submit" className="ml-auto" disabled={!hydrated || disabled || value.trim().length < 3}>
          {running ? "Running…" : "Ask"}
        </Button>
      </div>
    </form>
  );
}
