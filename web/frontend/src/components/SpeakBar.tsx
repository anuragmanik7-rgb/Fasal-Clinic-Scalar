import { Mic, Send } from "lucide-react";
import { useState } from "react";
import { useUi } from "@/lib/ui";
import { unlockAudio } from "@/lib/voice";

/** "Speak first" bar at the top of each tab: the mic (or a dictated/typed question) hands over to the Ask screen. */
export function SpeakBar({ onAsk, onListen, idPrefix }: { onAsk: (text: string) => void; onListen: () => void; idPrefix: string }) {
  const { t, lang } = useUi();
  const [typed, setTyped] = useState("");
  const id = `${idPrefix}-speak-text`;
  return (
    <div className="mt-6 rounded-lg border-2 border-haldi/60 bg-card p-4 md:p-5 lg:mt-10">
      <div className="flex items-center gap-4">
        <button
          type="button"
          onClick={() => {
            unlockAudio();
            onListen();
          }}
          aria-label={t("mic_start")}
          className="mic grid size-16 shrink-0 place-items-center rounded-full bg-haldi text-haldi-ink transition-transform active:scale-95"
        >
          <Mic className="size-8" aria-hidden="true" />
        </button>
        <div className="min-w-0">
          <p className="t-h3">{t("speak_bar_title")}</p>
          <p className="text-[15px] leading-snug text-ink-soft">{t("speak_bar_lead")}</p>
        </div>
      </div>
      <form
        className="mt-4"
        onSubmit={(e) => {
          e.preventDefault();
          const s = typed.trim();
          if (!s) return;
          unlockAudio();
          setTyped("");
          onAsk(s);
        }}
      >
        <label htmlFor={id} className="t-label mb-2 block">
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
        <p className="t-label mt-2 font-normal text-ink-soft">{t("wispr_hint")}</p>
      </form>
    </div>
  );
}
