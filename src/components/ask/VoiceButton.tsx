"use client";
import { useEffect, useRef, useState } from "react";
import { canListen, listen, voiceEnabled } from "@/lib/voice";

export function VoiceButton({ onTranscript, disabled }: { onTranscript: (text: string, final: boolean) => void; disabled?: boolean }) {
  const [supported, setSupported] = useState(false);
  const [on, setOn] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const stopRef = useRef<() => void>(() => {});
  useEffect(() => setSupported(canListen() && voiceEnabled()), []);
  if (!supported) return null;
  return (
    <>
      <button
        type="button"
        disabled={disabled}
        aria-pressed={on}
        aria-label={on ? "Stop voice input" : "Ask by voice"}
        title={error ?? (on ? "Listening…" : "Ask by voice")}
        onClick={() => {
          if (on) {
            stopRef.current();
            setOn(false);
            return;
          }
          setError(null);
          setOn(true);
          stopRef.current = listen(
            (t, f) => onTranscript(t, f),
            () => setOn(false),
            (m) => {
              setError(m);
              setOn(false);
            },
          );
        }}
        className={`inline-flex h-11 w-11 items-center justify-center rounded-[10px] border border-border ${on ? "pulse border-danger text-danger" : "text-muted hover:text-text"} disabled:opacity-50`}
      >
        <span aria-hidden>🎙</span>
      </button>
      {error && (
        <span role="status" className="sr-only">
          {error}
        </span>
      )}
    </>
  );
}
