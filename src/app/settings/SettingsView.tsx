"use client";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";
import { ApiError, post } from "@/lib/api";
import { clearByok, getByok, maskKey, setByok } from "@/lib/byok";
import { canListen, canSpeak } from "@/lib/voice";
import { TopBar } from "@/components/layout/TopBar";
import { Button } from "@/components/ui/Button";

export function SettingsView() {
  const { theme, setTheme } = useTheme();
  const [saved, setSaved] = useState<string | null>(null);
  const [key, setKey] = useState("");
  const [status, setStatus] = useState<{ ok: boolean; text: string } | null>(null);
  const [checking, setChecking] = useState(false);
  const [voiceOn, setVoiceOn] = useState(true);
  const [lang, setLang] = useState("en-IN");
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [voiceName, setVoiceName] = useState("");
  const [reduce, setReduce] = useState(false);
  const [support, setSupport] = useState({ listen: false, speak: false });

  useEffect(() => {
    setSaved(getByok());
    setVoiceOn(localStorage.getItem("nova.voice.enabled") !== "0");
    setLang(localStorage.getItem("nova.voice.lang") || "en-IN");
    setVoiceName(localStorage.getItem("nova.voice.name") || "");
    setReduce(localStorage.getItem("nova.reduceMotion") === "1");
    setSupport({ listen: canListen(), speak: canSpeak() });
    if (canSpeak()) {
      const load = () => setVoices(window.speechSynthesis.getVoices().filter((v) => v.lang.startsWith("en")));
      load();
      window.speechSynthesis.onvoiceschanged = load;
    }
  }, []);

  const saveKey = async () => {
    setChecking(true);
    setStatus(null);
    const k = key.trim();
    try {
      const prev = getByok();
      setByok(k);
      try {
        await post("/models/byok-check");
      } catch (e) {
        if (prev) setByok(prev);
        else clearByok();
        throw e;
      }
      setSaved(k);
      setKey("");
      setStatus({ ok: true, text: "Key works and is saved in this browser. Your daily limit is now higher." });
    } catch (e) {
      const err = e as ApiError;
      setStatus({ ok: false, text: `${err.message} ${err.hint ?? ""}` });
    } finally {
      setChecking(false);
    }
  };

  return (
    <div className="min-h-dvh">
      <TopBar />
      <main id="main" className="mx-auto max-w-3xl space-y-6 px-4 py-10">
        <h1 className="text-3xl font-semibold">Settings</h1>

        <section className="card space-y-3 p-5" aria-labelledby="byok">
          <h2 id="byok" className="text-lg font-semibold">
            Your own Gemini key (optional)
          </h2>
          <p className="text-sm text-muted">
            Get a free key at <span className="font-mono">aistudio.google.com</span> → Get API key. It is <strong className="text-text">stored only in this browser</strong> (localStorage) and sent only to this site&apos;s
            own API as a request header — never saved on the server or logged. With your key you get up to 100 questions a day.
          </p>
          {saved && (
            <p className="text-sm">
              Saved key: <span className="font-mono">{maskKey(saved)}</span>
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <label htmlFor="byok-input" className="sr-only">
              Gemini API key
            </label>
            <input id="byok-input" type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} placeholder="AIza…" className="h-11 min-w-0 flex-1 rounded-[10px] border border-border bg-surface-2 px-3 font-mono text-sm" />
            <Button onClick={saveKey} disabled={checking || key.trim().length < 20}>
              {checking ? "Checking…" : "Test & save"}
            </Button>
            {saved && (
              <Button
                variant="secondary"
                onClick={() => {
                  clearByok();
                  setSaved(null);
                  setStatus({ ok: true, text: "Key removed from this browser." });
                }}
              >
                Clear
              </Button>
            )}
          </div>
          {status && (
            <p role="status" className={`text-sm ${status.ok ? "text-success" : "text-danger"}`}>
              {status.text}
            </p>
          )}
        </section>

        <section className="card space-y-3 p-5" aria-labelledby="voice">
          <h2 id="voice" className="text-lg font-semibold">
            Voice
          </h2>
          <p className="text-sm text-muted">
            Uses your browser&apos;s free Web Speech API. Voice input: {support.listen ? "supported" : "not supported in this browser (try Chrome or Edge)"} · Read aloud: {support.speak ? "supported" : "not supported"}.
          </p>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="h-5 w-5"
              checked={voiceOn}
              onChange={(e) => {
                setVoiceOn(e.target.checked);
                localStorage.setItem("nova.voice.enabled", e.target.checked ? "1" : "0");
              }}
            />
            Show the microphone button
          </label>
          <label className="block text-sm">
            Language
            <select
              value={lang}
              onChange={(e) => {
                setLang(e.target.value);
                localStorage.setItem("nova.voice.lang", e.target.value);
              }}
              className="mt-1 block h-11 rounded-[10px] border border-border bg-surface-2 px-3"
            >
              <option value="en-IN">English (India)</option>
              <option value="en-US">English (US)</option>
              <option value="en-GB">English (UK)</option>
            </select>
          </label>
          {voices.length > 0 && (
            <label className="block text-sm">
              Read-aloud voice
              <select
                value={voiceName}
                onChange={(e) => {
                  setVoiceName(e.target.value);
                  localStorage.setItem("nova.voice.name", e.target.value);
                }}
                className="mt-1 block h-11 max-w-full rounded-[10px] border border-border bg-surface-2 px-3"
              >
                <option value="">Browser default</option>
                {voices.map((v) => (
                  <option key={v.name} value={v.name}>
                    {v.name} ({v.lang})
                  </option>
                ))}
              </select>
            </label>
          )}
        </section>

        <section className="card space-y-3 p-5" aria-labelledby="appearance">
          <h2 id="appearance" className="text-lg font-semibold">
            Appearance
          </h2>
          <fieldset className="flex gap-4 text-sm">
            <legend className="sr-only">Theme</legend>
            {["dark", "light"].map((t) => (
              <label key={t} className="flex items-center gap-2">
                <input type="radio" name="theme" checked={theme === t} onChange={() => setTheme(t)} className="h-4 w-4" />
                {t === "dark" ? "Dark" : "Light"}
              </label>
            ))}
          </fieldset>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="h-5 w-5"
              checked={reduce}
              onChange={(e) => {
                setReduce(e.target.checked);
                localStorage.setItem("nova.reduceMotion", e.target.checked ? "1" : "0");
                document.documentElement.classList.toggle("reduce-motion", e.target.checked);
              }}
            />
            Reduce motion
          </label>
        </section>
      </main>
    </div>
  );
}
