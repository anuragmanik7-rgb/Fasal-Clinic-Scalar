// Speaking and listening (docs/VOICE_API.md). One place decides how speech becomes text, for the Ask screen and the
// Check crop mic alike: the server's transcription when /api/voice/status says `stt`, else the browser's own
// SpeechRecognition (Chrome, Edge), else nothing (the page offers the text box). Replies are played from the server's
// audio, or spoken with the browser's speechSynthesis when there is none.
import { useCallback, useEffect, useRef, useState, type RefObject } from "react";
import type { Backend, VoiceStatus } from "./api";

export type SttMode = "server" | "browser" | "none";
export type MicPhase = "idle" | "listening" | "busy";
/** no_key: no way to turn speech into text here; blocked: mic permission refused; nothing: no speech heard. */
export type MicError = "no_key" | "blocked" | "nothing" | "failed";

/** Silence after speech that ends a recording, and the limits around it. */
const SILENCE_MS = 2200; // a farmer's pause mid-sentence must not end the recording
const MIN_LISTEN_MS = 3000; // never end on silence in the first 3 s
const NO_SPEECH_MS = 7000;
const MAX_MS = 25000;

/* ── /api/voice/status, asked once per page ─────────────────────────── */
const OFF: VoiceStatus = { stt: false, llm: false, tts: true, stt_model: null, llm_model: null };
let statusAsk: { backend: Backend; p: Promise<VoiceStatus> } | null = null;

export function voiceStatusOnce(backend: Backend): Promise<VoiceStatus> {
  if (!statusAsk || statusAsk.backend !== backend) {
    // an older server without the route: treat as "no server speech" and let the browser try
    statusAsk = { backend, p: backend.voiceStatus().catch(() => OFF) };
  }
  return statusAsk.p;
}

export function useVoiceStatus(backend: Backend): VoiceStatus | null {
  const [s, setS] = useState<VoiceStatus | null>(null);
  useEffect(() => {
    let live = true;
    void voiceStatusOnce(backend).then((v) => live && setS(v));
    return () => {
      live = false;
    };
  }, [backend]);
  return s;
}

/* ── which recogniser ───────────────────────────────────────────────── */
interface SpeechAlt {
  transcript: string;
}
interface SpeechResultLike {
  isFinal: boolean;
  0: SpeechAlt;
}
interface SpeechEventLike {
  results: ArrayLike<SpeechResultLike>;
}
interface Recognition {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  onresult: ((e: SpeechEventLike) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}
type RecognitionCtor = new () => Recognition;

function recognitionCtor(): RecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export const canRecord = () =>
  typeof window !== "undefined" && !!navigator.mediaDevices?.getUserMedia && "MediaRecorder" in window;

export function sttMode(status: VoiceStatus | null): SttMode | null {
  if (!status) return null;
  if (status.stt && canRecord()) return "server";
  if (recognitionCtor()) return "browser";
  return "none";
}

/** BCP 47 tag for the browser's recogniser and voices. Chhattisgarhi is heard and spoken as Hindi. */
export function speechLang(lang: string): string {
  const code = lang === "hne" ? "hi" : lang || "en";
  return `${code}-IN`;
}

/* ── listening ──────────────────────────────────────────────────────── */
interface SpeechInputOptions {
  lang: string;
  backend: Backend;
  mode: SttMode | null;
  /** the final words */
  onText: (text: string, heardLang?: string) => void;
  /** words so far, while the browser is still listening */
  onInterim?: (text: string) => void;
  /** gets a --level custom property (0–1) while the server path records */
  meterRef?: RefObject<HTMLElement | null>;
  /** no speech was heard (the hands-free loop re-prompts once, then pauses) */
  onNothing?: () => void;
}

export function useSpeechInput({ lang, backend, mode, onText, onInterim, meterRef, onNothing }: SpeechInputOptions) {
  const [phase, setPhase] = useState<MicPhase>("idle");
  const [error, setErrorState] = useState<MicError | null>(null);
  // a listen the page started by itself (after a reply that asked a question) fails quietly
  const quiet = useRef(false);
  const setError = useCallback((e: MicError | null) => {
    if (!e || !quiet.current) setErrorState(e);
  }, []);
  const stopRef = useRef<(() => void) | null>(null);
  const cancelRef = useRef<(() => void) | null>(null);
  // the latest callbacks, so a recording started before a re-render reports to the current ones
  const cb = useRef({ onText, onInterim, onNothing });
  cb.current = { onText, onInterim, onNothing };

  useEffect(() => () => cancelRef.current?.(), []);

  const startServer = useCallback(async () => {
    let stream: MediaStream;
    try {
      // No browser noise suppression: laptop mic arrays already clean the sound, and doing it twice mutes quiet
      // speech. The speech-to-text model copes with background noise itself.
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: false, autoGainControl: true } });
    } catch (e) {
      setError((e as DOMException)?.name === "NotAllowedError" ? "blocked" : "failed");
      return;
    }
    let rec: MediaRecorder;
    try {
      rec = new MediaRecorder(stream);
    } catch {
      stream.getTracks().forEach((tr) => tr.stop());
      setError("failed");
      return;
    }
    const chunks: Blob[] = [];
    let cancelled = false;
    let heard = false;
    let silentEnd = false; // stopped by the no-speech timer

    // Web Audio level meter: the recording ends after SILENCE_MS of quiet that follows speech.
    const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    let ctx: AudioContext | null = null;
    let timer = 0;
    try {
      if (AC) {
        ctx = new AC();
        const an = ctx.createAnalyser();
        an.fftSize = 1024;
        ctx.createMediaStreamSource(stream).connect(an);
        const buf = new Float32Array(an.fftSize);
        const t0 = performance.now();
        let lastLoud = t0;
        let floor = 0.008; // running noise floor
        let loudRun = 0;
        timer = window.setInterval(() => {
          an.getFloatTimeDomainData(buf);
          let sum = 0;
          for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
          const rms = Math.sqrt(sum / buf.length);
          const now = performance.now();
          const thr = Math.max(0.018, floor * 2.6);
          if (rms > thr) {
            loudRun++;
            if (loudRun >= 6) heard = true; // ~300 ms of voice, not a click or a bump
            lastLoud = now;
          } else {
            loudRun = 0;
            floor = floor * 0.94 + rms * 0.06;
          }
          meterRef?.current?.style.setProperty("--level", Math.min(1, rms / 0.12).toFixed(3));
          if (heard && now - lastLoud > SILENCE_MS && now - t0 > MIN_LISTEN_MS) finish();
          else if (!heard && now - t0 > NO_SPEECH_MS) {
            silentEnd = true;
            finish();
          } else if (now - t0 > MAX_MS) finish();
        }, 50);
      }
    } catch {
      /* no analyser: the farmer taps again to stop */
    }

    const cleanup = () => {
      window.clearInterval(timer);
      meterRef?.current?.style.setProperty("--level", "0");
      void ctx?.close().catch(() => {});
      ctx = null;
      stream.getTracks().forEach((tr) => tr.stop());
      stopRef.current = null;
      cancelRef.current = null;
    };
    function finish() {
      window.clearInterval(timer);
      if (rec.state === "recording") rec.stop();
    }

    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    rec.onstop = async () => {
      cleanup();
      if (cancelled) return;
      const type = rec.mimeType || "audio/webm";
      const blob = new Blob(chunks, { type });
      if (silentEnd || blob.size < 1200) {
        setPhase("idle");
        setError("nothing");
        cb.current.onNothing?.();
        return;
      }
      const ext = type.includes("ogg") ? "ogg" : type.includes("mp4") ? "mp4" : type.includes("wav") ? "wav" : "webm";
      setPhase("busy");
      try {
        const res = await backend.transcribe(blob, `speech.${ext}`, "auto");
        setPhase("idle");
        if (res.text?.trim()) cb.current.onText(res.text.trim(), res.lang || undefined);
        else {
          const nothing = res.error === "empty" || res.error === "empty_audio";
          setError(res.error === "no_key" ? "no_key" : nothing ? "nothing" : "failed");
          if (nothing) cb.current.onNothing?.();
        }
      } catch {
        setPhase("idle");
        setError("failed");
      }
    };
    stopRef.current = finish;
    cancelRef.current = () => {
      cancelled = true;
      finish();
      cleanup();
      setPhase("idle");
    };
    rec.start();
    setPhase("listening");
  }, [backend, lang, meterRef, setError]);

  const startBrowser = useCallback(() => {
    const Ctor = recognitionCtor();
    if (!Ctor) {
      setError("no_key");
      return;
    }
    let r: Recognition;
    try {
      r = new Ctor();
    } catch {
      setError("failed");
      return;
    }
    r.lang = speechLang(lang);
    r.interimResults = true;
    r.continuous = false; // the recogniser ends on its own after a pause
    r.maxAlternatives = 1;
    let final = "";
    let interim = "";
    let err: string | null = null;
    let cancelled = false;
    let quiet = 0;
    const noSpeech = window.setTimeout(() => !final && !interim && r.stop(), NO_SPEECH_MS);
    r.onresult = (e) => {
      final = "";
      interim = "";
      for (let i = 0; i < e.results.length; i++) {
        const res = e.results[i];
        if (res.isFinal) final += res[0].transcript;
        else interim += res[0].transcript;
      }
      cb.current.onInterim?.(`${final}${interim}`.trim());
      // the same 1.5 s rule as the server path, in case the recogniser waits longer
      window.clearTimeout(quiet);
      quiet = window.setTimeout(() => r.stop(), SILENCE_MS);
    };
    r.onerror = (e) => {
      err = e.error;
    };
    r.onend = () => {
      window.clearTimeout(noSpeech);
      window.clearTimeout(quiet);
      stopRef.current = null;
      cancelRef.current = null;
      setPhase("idle");
      if (cancelled) return;
      const text = `${final}${interim}`.trim();
      if (text) cb.current.onText(text);
      else if (err === "not-allowed" || err === "service-not-allowed") setError("blocked");
      else if (err === "network" || err === "language-not-supported" || err === "audio-capture") setError("failed");
      else {
        setError("nothing");
        cb.current.onNothing?.();
      }
    };
    stopRef.current = () => r.stop();
    cancelRef.current = () => {
      cancelled = true;
      try {
        r.abort();
      } catch {
        /* already ended */
      }
    };
    try {
      r.start();
      setPhase("listening");
    } catch {
      window.clearTimeout(noSpeech);
      setError("failed");
    }
  }, [lang, setError]);

  const start = useCallback((auto = false) => {
    if (phase !== "idle" || !mode) return;
    quiet.current = false;
    setError(null);
    quiet.current = auto;
    if (mode === "none") setError("no_key");
    else if (mode === "browser") startBrowser();
    else void startServer();
  }, [phase, mode, startBrowser, startServer, setError]);

  const stop = useCallback(() => stopRef.current?.(), []);
  const cancel = useCallback(() => cancelRef.current?.(), []);
  const clearError = useCallback(() => setErrorState(null), []);

  return { phase, error, start, stop, cancel, clearError };
}

/* ── speaking ───────────────────────────────────────────────────────── */
// One audio element for every reply. Playing a silent clip on it inside the mic tap unlocks it on iOS,
// so a reply that arrives seconds later may still play out loud.
let player: HTMLAudioElement | null = null;
const SILENT = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA=";

export function audioPlayer(): HTMLAudioElement {
  if (!player) {
    player = new Audio();
    player.preload = "auto";
  }
  return player;
}

export function unlockAudio(): void {
  const a = audioPlayer();
  if (!a.paused && a.src && a.src !== SILENT) return;
  try {
    a.onended = a.onpause = a.onerror = null; // the last reply's handlers must not hear the silent clip
    a.src = SILENT;
    void a.play().catch(() => {});
  } catch {
    /* nothing to unlock */
  }
  // speechSynthesis needs the same nudge on some phones
  try {
    if ("speechSynthesis" in window && !speechSynthesis.speaking) speechSynthesis.cancel();
  } catch {
    /* no synthesis */
  }
}

export const canSpeak = () => typeof window !== "undefined" && "speechSynthesis" in window;

function pickVoice(tag: string): SpeechSynthesisVoice | null {
  const voices = canSpeak() ? speechSynthesis.getVoices() : [];
  const norm = (s: string) => s.replace("_", "-").toLowerCase();
  const want = norm(tag);
  const base = want.split("-")[0];
  return voices.find((v) => norm(v.lang) === want) ?? voices.find((v) => norm(v.lang).startsWith(`${base}-`) || norm(v.lang) === base) ?? null;
}

/** Speaks `text` with the browser's voice. Calls onEnd once (also when it cannot speak). */
export function speakText(text: string, lang: string, onEnd: () => void): void {
  if (!canSpeak() || !text.trim()) {
    onEnd();
    return;
  }
  let done = false;
  const end = () => {
    if (done) return;
    done = true;
    onEnd();
  };
  try {
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    const tag = speechLang(lang);
    u.lang = tag;
    const v = pickVoice(tag);
    if (v) u.voice = v;
    u.rate = 0.95;
    u.onend = end;
    u.onerror = end;
    speechSynthesis.speak(u);
    // some engines never fire onend for a voice they lack: give up after a generous read time
    window.setTimeout(end, 2500 + text.length * 120);
  } catch {
    end();
  }
}

export function stopSpeaking(): void {
  try {
    if (canSpeak()) speechSynthesis.cancel();
  } catch {
    /* ignore */
  }
  const a = player;
  if (a && !a.paused) a.pause();
}

/** Stops the reply voice and every other playing clip (the result slip's Listen player too). */
export function stopAllSound(): void {
  stopSpeaking();
  try {
    document.querySelectorAll("audio").forEach((el) => {
      if (!el.paused) el.pause();
    });
  } catch {
    /* no document */
  }
}

// Switching to another tab of the app, or away from the window, ends whatever is being spoken
if (typeof window !== "undefined") {
  window.addEventListener("hashchange", stopAllSound);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) stopAllSound();
  });
}
