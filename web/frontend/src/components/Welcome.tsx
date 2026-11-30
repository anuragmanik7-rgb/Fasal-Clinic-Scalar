import { ArrowRight, ClipboardCheck, CloudRain, IndianRupee, Leaf, Mic, Phone } from "lucide-react";
import { useEffect, useRef } from "react";
import { useUi } from "@/lib/ui";
import { unlockAudio } from "@/lib/voice";

const FEATURES = [
  [Leaf, "welcome_f1"],
  [CloudRain, "welcome_f2"],
  [IndianRupee, "welcome_f3"],
  [ClipboardCheck, "welcome_f4"],
  [Phone, "welcome_f5"],
] as const;

/** First-open pop-up: what the app does and its five features; Continue goes to the Ask (voice) screen. */
export function Welcome({ onContinue }: { onContinue: () => void }) {
  const { t } = useUi();
  const btnRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    btnRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onContinue();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onContinue]);

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-ink/50 p-4 backdrop-blur-sm" role="presentation">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="welcome-title"
        className="max-h-[92dvh] w-full max-w-lg overflow-y-auto rounded-xl border border-rule bg-paper p-5 shadow-2xl md:p-7"
      >
        <div className="flex items-center gap-3">
          <span className="grid size-12 shrink-0 place-items-center rounded-full bg-haldi text-haldi-ink">
            <Mic className="size-6" aria-hidden="true" />
          </span>
          <p className="t-label font-semibold uppercase tracking-wide text-haldi">{t("ask_kicker")}</p>
        </div>
        <h2 id="welcome-title" className="mt-3 text-[26px] font-bold leading-tight">
          {t("welcome_title")}
        </h2>
        <p className="mt-2 text-ink-soft">{t("welcome_lead")}</p>

        <p className="t-label mt-5 mb-2 font-semibold">{t("welcome_list")}</p>
        <ol className="flex flex-col gap-2">
          {FEATURES.map(([Icon, key], i) => (
            <li key={key} className="flex items-center gap-3 rounded-md border border-rule bg-card px-3 py-2.5">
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

        <button
          ref={btnRef}
          type="button"
          className="btn btn-primary mt-6 w-full"
          onClick={() => {
            unlockAudio();
            onContinue();
          }}
        >
          <span>{t("welcome_continue")}</span>
          <ArrowRight className="size-5" aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}
