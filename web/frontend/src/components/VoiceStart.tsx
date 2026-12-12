// The first screen: voice, not a text dialog. One huge mic; the tap is also the gesture browsers need before the
// app may speak, so it plays the spoken welcome and then listens on its own (Ask screen, hands-free).
import { ChevronDown, ClipboardCheck, CloudRain, IndianRupee, Keyboard, Leaf, Mic, Phone } from "lucide-react";
import { useEffect, useRef } from "react";
import { useUi } from "@/lib/ui";
import { cn } from "@/lib/utils";
import { unlockAudio } from "@/lib/voice";

const FEATURES = [
  [Leaf, "welcome_f1"],
  [CloudRain, "welcome_f2"],
  [IndianRupee, "welcome_f3"],
  [ClipboardCheck, "welcome_f4"],
  [Phone, "welcome_f5"],
] as const;

interface Props {
  onStart: () => void;
  onType: () => void;
  onLang: (code: string) => void;
}

export function VoiceStart({ onStart, onType, onLang }: Props) {
  const { t, lang, meta } = useUi();
  const micRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    micRef.current?.focus({ preventScroll: true });
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onType();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onType]);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="vs-title"
      className="fixed inset-0 z-50 overflow-y-auto bg-paper"
    >
      <div className="mx-auto flex min-h-dvh w-full max-w-lg flex-col items-center px-5 pb-8 pt-8 text-center">
        <span className="wordmark text-[28px]" id="vs-title">
          {t("brand")}
        </span>
        <p className="mt-1 text-ink-soft">{t("tagline")}</p>

        {meta.languages?.length > 0 && (
          <div className="mt-6 w-full">
            <p className="t-label mb-2">{t("vs_lang")}</p>
            <ul className="flex flex-wrap justify-center gap-2">
              {meta.languages.map((l) => (
                <li key={l.code}>
                  <button
                    type="button"
                    lang={l.code === "hne" ? "hi" : l.code}
                    aria-pressed={l.code === lang}
                    onClick={() => onLang(l.code)}
                    className={cn("chip min-h-11", l.code === lang && "border-ink bg-ink text-paper")}
                  >
                    {l.native}
                  </button>
                </li>
              ))}
            </ul>
            {meta.more_languages_soon && <p className="mt-2 text-[14px] text-ink-soft">{t("vs_more")}</p>}
          </div>
        )}

        <div className="flex flex-1 flex-col items-center justify-center py-8">
          <button
            ref={micRef}
            type="button"
            onClick={() => {
              unlockAudio(); // inside the tap, so the welcome may play out loud
              onStart();
            }}
            aria-describedby="vs-sub"
            className="mic vs-mic relative grid size-44 place-items-center rounded-full bg-haldi text-haldi-ink shadow-xl transition-transform active:scale-95"
          >
            <span aria-hidden="true" className="vs-halo pointer-events-none absolute inset-0 rounded-full" />
            <Mic className="relative size-20" aria-hidden="true" />
            <span className="sr-only">{t("vs_tap")}</span>
          </button>
          <p className="t-display-s mt-6" aria-hidden="true">
            {t("vs_tap")}
          </p>
          <p id="vs-sub" className="mt-2 max-w-[32ch] text-[17px] leading-snug text-ink-soft">
            {t("vs_sub")}
          </p>
        </div>

        <details className="w-full rounded-md border border-rule bg-card text-left">
          <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between gap-3 px-4 py-2 font-semibold">
            <span>{t("vs_features")}</span>
            <ChevronDown className="size-5 shrink-0 text-ink-soft" aria-hidden="true" />
          </summary>
          <ol className="flex flex-col gap-2 px-3 pb-3">
            {FEATURES.map(([Icon, key], i) => (
              <li key={key} className="flex items-center gap-3 rounded-md border border-rule bg-paper px-3 py-2.5">
                <span className="grid size-9 shrink-0 place-items-center rounded-full bg-haldi/20 text-haldi">
                  <Icon className="size-5" aria-hidden="true" />
                </span>
                <span className="min-w-0 leading-snug">
                  <span className="font-semibold">{i + 1}. </span>
                  {t(key)}
                </span>
              </li>
            ))}
          </ol>
        </details>

        <button type="button" className="btn btn-quiet mt-3" onClick={onType}>
          <Keyboard className="size-5" aria-hidden="true" />
          <span>{t("vs_type_instead")}</span>
        </button>
      </div>
    </div>
  );
}
