// First visit only: a short card on what Fasal Clinic is, why it is voice first and what it does,
// then "Skip to the main menu" or "Take the guided tour" (one card per tab, the tab shown behind it).
import { ArrowLeft, ArrowRight, Mic, X } from "lucide-react";
import { useEffect, useRef } from "react";
import { useUi } from "@/lib/ui";
import { WhatsAppLine } from "./WhatsAppLine";
import type { Section } from "@/lib/route";

export const TOUR: Section[] = ["ask", "check", "weather", "market", "loss", "help", "why"];
const FEATURES = ["intro_f1", "intro_f2", "intro_f3", "intro_f4", "intro_f5", "intro_f6"] as const;

export function Intro({ onSkip, onTour }: { onSkip: () => void; onTour: () => void }) {
  const { t } = useUi();
  const skipRef = useRef<HTMLButtonElement>(null);
  useEffect(() => skipRef.current?.focus(), []);
  return (
    <div className="fixed inset-0 z-50 grid place-items-center overflow-y-auto bg-ink/60 p-3 backdrop-blur-sm" role="dialog" aria-modal="true" aria-labelledby="intro-title">
      <div className="fade-in my-4 w-full max-w-2xl rounded-lg border border-rule bg-paper p-5 shadow-xl md:p-7">
        <div className="flex items-center gap-3">
          <span className="grid size-12 shrink-0 place-items-center rounded-full bg-haldi text-haldi-ink">
            <Mic className="size-6" aria-hidden="true" />
          </span>
          <h2 id="intro-title" className="t-h2">
            {t("intro_kicker")}
          </h2>
        </div>

        <h3 className="t-label mt-5 font-semibold uppercase tracking-wide text-haldi">{t("intro_what_t")}</h3>
        <p className="mt-1 leading-snug">{t("intro_what")}</p>

        <h3 className="t-label mt-4 font-semibold uppercase tracking-wide text-haldi">{t("intro_why_t")}</h3>
        <p className="mt-1 leading-snug">{t("intro_why")}</p>

        <h3 className="t-label mt-4 font-semibold uppercase tracking-wide text-haldi">{t("intro_feat_t")}</h3>
        <ul className="mt-2 grid grid-cols-1 gap-x-4 gap-y-1.5 sm:grid-cols-2">
          {FEATURES.map((k) => (
            <li key={k} className="flex items-start gap-2 leading-snug">
              <span className="mt-[7px] size-2 shrink-0 rounded-full bg-haldi" aria-hidden="true" />
              <span>{t(k)}</span>
            </li>
          ))}
        </ul>

        <WhatsAppLine className="mt-4" />

        <div className="mt-6 flex flex-col gap-3 sm:flex-row">
          <button ref={skipRef} type="button" className="btn btn-line flex-1 justify-center" onClick={onSkip}>
            {t("intro_skip")}
          </button>
          <button type="button" className="btn flex-1 justify-center bg-haldi text-haldi-ink" onClick={onTour}>
            <span>{t("intro_tour")}</span>
            <ArrowRight className="size-5" aria-hidden="true" />
          </button>
        </div>
      </div>
    </div>
  );
}

export function TourCard({ step, bottom, onStep, onDone }: { step: number; bottom: number; onStep: (n: number) => void; onDone: () => void }) {
  const { t } = useUi();
  const s = TOUR[step];
  const last = step === TOUR.length - 1;
  return (
    <div className="fixed inset-x-0 z-50 px-3" style={{ bottom: bottom + 12 }} role="dialog" aria-labelledby="tour-title" aria-live="polite">
      <div className="fade-in mx-auto w-full max-w-xl rounded-lg border-2 border-haldi bg-paper p-4 shadow-2xl md:p-5">
        <div className="flex items-start gap-3">
          <span className="t-label shrink-0 rounded-full bg-ink px-2.5 py-1 font-semibold text-paper">
            {step + 1} / {TOUR.length}
          </span>
          <h2 id="tour-title" className="t-h3 min-w-0 flex-1">
            {t(`tour_${s}_t`)}
          </h2>
          <button type="button" className="-m-1 p-1 text-ink-soft" onClick={onDone} aria-label={t("tour_close")}>
            <X className="size-5" aria-hidden="true" />
          </button>
        </div>
        <p className="mt-2 leading-snug">{t(`tour_${s}_b`)}</p>
        <div className="mt-4 flex items-center gap-2">
          {step > 0 && (
            <button type="button" className="btn btn-quiet px-3" onClick={() => onStep(step - 1)}>
              <ArrowLeft className="size-5" aria-hidden="true" />
              <span>{t("tour_back")}</span>
            </button>
          )}
          <button type="button" className="btn ml-auto bg-haldi px-5 text-haldi-ink" onClick={() => (last ? onDone() : onStep(step + 1))}>
            <span>{last ? t("tour_done") : t("tour_next")}</span>
            {last ? <Mic className="size-5" aria-hidden="true" /> : <ArrowRight className="size-5" aria-hidden="true" />}
          </button>
        </div>
      </div>
    </div>
  );
}
