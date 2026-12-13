import { Mic, Send, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { useUi } from "@/lib/ui";
import { audioPlayer, canSpeak, sttMode, unlockAudio, useSpeechInput, useVoiceStatus } from "@/lib/voice";

/** A reply (or the welcome) still playing out loud: don't open the mic over it. */
const replyPlaying = () => {
  const a = audioPlayer();
  return (!a.paused && !a.ended) || (canSpeak() && window.speechSynthesis.speaking);
};

/**
 * Voice first, on every tab: the page opens already listening ("I'm listening… tell me your problem").
 * What the farmer says goes to the Ask screen, which answers out loud. Typing is the fallback, at the bottom.
 */
export function SpeakBar({ onAsk, idPrefix, quiet }: { onAsk: (text: string, spoken?: { heardLang?: string }) => void; idPrefix: string; quiet?: boolean }) {
  const { t, lang, backend } = useUi();
  const mode = sttMode(useVoiceStatus(backend));
  const [typed, setTyped] = useState("");
  const [interim, setInterim] = useState("");
  const meterRef = useRef<HTMLSpanElement>(null);
  const id = `${idPrefix}-speak-text`;
  const speech = useSpeechInput({
    lang,
    backend,
    mode,
    meterRef,
    onInterim: setInterim,
    onText: (s, heard) => {
      setInterim("");
      onAsk(s, { heardLang: heard });
    },
  });
  const listening = speech.phase === "listening";
  const busy = speech.phase === "busy";
  const noVoice = mode === "none";

  // open listening as soon as the page shows (after any reply still playing has finished)
  const startRef = useRef(speech.start);
  startRef.current = speech.start;
  useEffect(() => {
    if (!mode || mode === "none" || quiet) return; // quiet during the guided tour
    let tries = 0;
    const timer = window.setInterval(() => {
      if (replyPlaying() && tries++ < 60) return; // wait up to ~30 s for a reply to finish
      window.clearInterval(timer);
      startRef.current(true);
    }, 400);
    return () => window.clearInterval(timer);
  }, [mode, quiet]);

  const onMic = () => {
    unlockAudio();
    if (listening) return speech.stop();
    if (busy) return;
    setInterim("");
    speech.start();
  };

  const err = speech.error;
  const status = listening
    ? t("voice_listening")
    : busy
      ? t("voice_thinking")
      : err === "blocked"
        ? t("voice_mic_blocked")
        : err === "no_key"
          ? t("voice_no_key")
          : err === "failed"
            ? t("transcribe_failed")
            : t("speak_bar_title");

  return (
    <section aria-labelledby={`${idPrefix}-speak-status`} className="mt-6 rounded-lg border-2 border-haldi/60 bg-card p-5 md:p-6 lg:mt-10">
      {!noVoice && (
        <div className="flex flex-col items-center text-center">
          <button
            type="button"
            onClick={onMic}
            disabled={busy}
            aria-pressed={listening}
            aria-label={listening ? t("mic_stop") : t("mic_start")}
            className={cn(
              "mic relative grid size-24 shrink-0 place-items-center rounded-full bg-haldi text-haldi-ink transition-transform active:scale-95 disabled:cursor-progress",
              listening && "mic-on",
              listening && mode === "browser" && "mic-pulse",
            )}
          >
            <span ref={meterRef} aria-hidden="true" className="mic-ring pointer-events-none absolute inset-0 rounded-full" />
            <span className="relative">
              {listening ? <Square className="size-9 fill-current" aria-hidden="true" /> : <Mic className="size-11" aria-hidden="true" />}
            </span>
          </button>
          <p id={`${idPrefix}-speak-status`} role="status" aria-live="polite" className="t-h3 mt-4 max-w-[30ch]">
            {status}
          </p>
          <p className="mt-1 max-w-[46ch] text-[15px] leading-snug text-ink-soft">
            {interim ? <span className="italic text-ink">“{interim}”</span> : listening ? t("mic_stop") : t("speak_bar_lead")}
          </p>
        </div>
      )}
      <form
        className={cn("mx-auto w-full max-w-md", !noVoice && "mt-5 border-t border-rule pt-4")}
        onSubmit={(e) => {
          e.preventDefault();
          const s = typed.trim();
          if (!s) return;
          unlockAudio();
          speech.cancel();
          setTyped("");
          onAsk(s);
        }}
      >
        <label htmlFor={id} className="t-label mb-2 block font-normal text-ink-soft">
          {t("voice_type_label")}
        </label>
        <div className="flex gap-2">
          <input
            id={id}
            type="text"
            lang={lang}
            enterKeyHint="send"
            autoComplete="off"
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            placeholder={t("voice_type_placeholder")}
            className="field min-w-0 flex-1"
          />
          <button type="submit" className="btn btn-line shrink-0 px-4" disabled={!typed.trim()}>
            <Send className="size-5" aria-hidden="true" />
            <span>{t("voice_send")}</span>
          </button>
        </div>
      </form>
    </section>
  );
}
