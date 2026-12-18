// Web Speech API wrappers (free, in-browser). Recognition works in Chrome/Edge/Safari, not Firefox.

/* eslint-disable @typescript-eslint/no-explicit-any */
type Recognition = any;

export function speechRecognitionCtor(): (new () => Recognition) | null {
  if (typeof window === "undefined") return null;
  const w = window as any;
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

export function canListen(): boolean {
  return speechRecognitionCtor() !== null;
}

export function canSpeak(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

export function voiceLang(): string {
  if (typeof window === "undefined") return "en-IN";
  return window.localStorage.getItem("nova.voice.lang") || "en-IN";
}

export function voiceEnabled(): boolean {
  if (typeof window === "undefined") return true;
  return window.localStorage.getItem("nova.voice.enabled") !== "0";
}

export function listen(onText: (text: string, final: boolean) => void, onEnd: () => void, onError: (msg: string) => void): () => void {
  const Ctor = speechRecognitionCtor();
  if (!Ctor) {
    onError("Voice input isn't supported in this browser.");
    return () => {};
  }
  const rec: Recognition = new Ctor();
  rec.lang = voiceLang();
  rec.interimResults = true;
  rec.continuous = false;
  rec.onresult = (e: any) => {
    let text = "";
    let final = false;
    for (let i = e.resultIndex; i < e.results.length; i++) {
      text += e.results[i][0].transcript;
      if (e.results[i].isFinal) final = true;
    }
    onText(text, final);
  };
  rec.onerror = (e: any) => onError(e?.error === "not-allowed" ? "Microphone permission was denied." : "Voice input stopped.");
  rec.onend = onEnd;
  rec.start();
  return () => rec.stop();
}

export function speak(text: string, onEnd?: () => void): void {
  if (!canSpeak()) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = voiceLang();
  const preferred = window.localStorage.getItem("nova.voice.name");
  const voice = window.speechSynthesis.getVoices().find((v) => v.name === preferred);
  if (voice) u.voice = voice;
  u.onend = () => onEnd?.();
  window.speechSynthesis.speak(u);
}

export function stopSpeaking(): void {
  if (canSpeak()) window.speechSynthesis.cancel();
}
