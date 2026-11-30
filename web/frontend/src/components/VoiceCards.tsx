// Compact cards under a spoken reply (docs/VOICE_API.md `card`): the verdict, the risk or the diagnosis at a glance,
// built from the same pieces as the full sections, each with a link that opens its section with the same pick.
import { CircleCheck, Phone, ShieldAlert, ShieldCheck, Store } from "lucide-react";
import type { ReactNode } from "react";
import type { Helpline, MarketAdvice, ResultData, VoiceCard, WeatherAdvice } from "@/lib/api";
import { adviceSteps, cap, isUncertain, numberFmt, riskCount, verdictText } from "@/lib/text";
import { intlLocale, useUi } from "@/lib/ui";
import { dateSpan, sortedAlerts, threatName, wxText } from "@/lib/weather";
import { cn } from "@/lib/utils";
import { RowArrow } from "./marks";
import { Gauge } from "./slip-parts";
import { LevelMark, RainStrip } from "./Weather";

export interface CardActions {
  /** open a section with this card's crop and place */
  onOpen: (card: VoiceCard, where: { crop?: string | null; state?: string | null; district?: string | null }) => void;
}

/** `intent` "water" shows the irrigation side of a weather payload (the server sends water as a weather card). */
export function VoiceCardView({ card, where, intent, onOpen }: { card: VoiceCard; where: { crop?: string | null; state?: string | null; district?: string | null }; intent?: string } & CardActions) {
  const open = () => onOpen(card, where);
  switch (card.type) {
    case "market":
      return <MarketCard m={card.data} onOpen={open} />;
    case "weather":
    case "water":
      return <WeatherCard w={card.data} water={card.type === "water" || intent === "water"} crop={where.crop ?? null} onOpen={open} />;
    case "diagnose":
      return <DiagnoseCard r={card.data} onOpen={open} />;
    case "helpline":
      return <HelplineCard h={card.data} onOpen={open} />;
    default:
      return null;
  }
}

function Shell({ label, children, link, onOpen }: { label: string; children: ReactNode; link: string; onOpen: () => void }) {
  return (
    <div className="fade-in mt-3 min-w-0 rounded-md border border-rule bg-paper/60 px-4 py-4">
      <p className="text-[15px] leading-snug text-ink-soft">{label}</p>
      {children}
      <button type="button" className="btn btn-line mt-3 w-full justify-between text-left sm:w-auto" onClick={onOpen}>
        <span>{link}</span>
        <RowArrow />
      </button>
    </div>
  );
}

function MarketCard({ m, onOpen }: { m: MarketAdvice; onOpen: () => void }) {
  const { t, lang } = useUi();
  const price = m.current?.price;
  const noData = m.advice === "no_data" || !m.current;
  return (
    <Shell label={`${t("market_title")} · ${cap(m.crop)}${m.district ? ` · ${m.district}` : ""}`} link={t("slip_market_link")} onOpen={onOpen}>
      <p className="t-h2 mt-0.5">{noData ? t("advice_no_data") : verdictText(t, m, lang)}</p>
      {price != null && (
        <p className="mt-1 flex flex-wrap items-baseline gap-x-2">
          <span className="text-[15px] text-ink-soft">{t("price_now")}</span>
          <span className="t-num text-[24px] leading-tight">₹{numberFmt(lang, price)}</span>
          <span className="text-[15px] text-ink-soft">{t("per_quintal")}</span>
        </p>
      )}
      {m.msp != null && (
        <p className="t-num text-[15px] font-medium text-ink-soft">
          {t("msp_line")} ₹{numberFmt(lang, m.msp)}
        </p>
      )}
      {m.best_mandi && (
        <p className="mt-2 flex items-start gap-2.5">
          <Store className="mt-0.5 size-5 shrink-0 text-ink-soft" aria-hidden="true" />
          <span className="min-w-0">{t("best_mandi", { district: m.best_mandi.district, price: numberFmt(lang, m.best_mandi.price) })}</span>
        </p>
      )}
    </Shell>
  );
}

function WeatherCard({ w, water, crop, onOpen }: { w: WeatherAdvice; water: boolean; crop: string | null; onOpen: () => void }) {
  const { t, lang } = useUi();
  const loc = intlLocale(lang);
  if (!w.available) {
    return (
      <Shell label={t("nav_weather")} link={t("slip_weather_link")} onOpen={onOpen}>
        <p className="t-h3 mt-0.5">{t("weather_unavailable")}</p>
      </Shell>
    );
  }
  const alerts = sortedAlerts(w).slice(0, 2);
  const summary = wxText(t, w.irrigation?.summary, lang);
  const days = (w.days ?? []).slice(0, 7);
  const label = `${t(water ? "water_title" : "rain_title")}${crop ? ` · ${cap(crop)}` : ""}${w.location?.district ? ` · ${w.location.district}` : ""}`;
  return (
    <Shell label={label} link={t("slip_weather_link")} onOpen={onOpen}>
      {water && summary && <p className="t-h3 mt-0.5">{summary}</p>}
      {water && w.irrigation?.paddy && summary !== t("paddy_water") && <p className="mt-1 text-[15px] leading-snug text-ink-soft">{t("paddy_water")}</p>}
      {!water && days.length > 0 && (
        <>
          <p className="t-label mt-2">{t("rain_next7")}</p>
          <RainStrip days={days} />
        </>
      )}
      {alerts.length > 0 ? (
        <div className="mt-3 border-t border-rule pt-3">
          <p className="font-semibold">{riskCount(t, sortedAlerts(w).length, lang)}</p>
          <ul className="mt-1 space-y-2">
            {alerts.map((a) => (
              <li key={a.id} className={cn("border-l-4 pl-3", a.level === "high" ? "border-l-laterite" : "border-l-haldi")}>
                <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                  <span className="font-semibold">{threatName(t, a.threat)}</span>
                  <LevelMark level={a.level} />
                </p>
                <p className="t-num text-[15px] font-medium text-ink-soft">{dateSpan(loc, a.from, a.to)}</p>
                {a.action && <p className="text-[15px] leading-snug">{wxText(t, a.action, lang)}</p>}
              </li>
            ))}
          </ul>
        </div>
      ) : (
        !water && (
          <p className="mt-3 flex items-start gap-2.5">
            <CircleCheck className="mt-0.5 size-5 shrink-0 text-dhaan" aria-hidden="true" />
            <span className="min-w-0">{t("alerts_none", { crop: cap(crop ?? "") })}</span>
          </p>
        )
      )}
    </Shell>
  );
}

function DiagnoseCard({ r, onOpen }: { r: ResultData; onOpen: () => void }) {
  const { t } = useUi();
  const lang = r.lang || "en";
  const uncertain = isUncertain(r);
  const d = r.diagnosis;
  const steps = adviceSteps(r).slice(0, 3);
  const blocked = r.compliance ? !r.compliance.allowed : false;
  return (
    <Shell label={t("diagnosis")} link={t("voice_open_advice")} onOpen={onOpen}>
      <p className="t-h2 mt-0.5">{!uncertain && d ? d.name : t("uncertain_title")}</p>
      <dl className="mt-1 flex flex-wrap items-center gap-x-5 gap-y-1">
        {r.crop && (
          <div className="flex items-baseline gap-2">
            <dt className="text-[15px] text-ink-soft">{t("crop")}</dt>
            <dd className="font-semibold">{cap(r.crop)}</dd>
          </div>
        )}
        {d && !d.invalid_image && d.confidence > 0 && (
          <div className="flex items-center gap-2">
            <dt className="text-[15px] text-ink-soft">{t("confidence")}</dt>
            <dd>
              <Gauge value={d.confidence * 100} label={`${numberFmt(lang, d.confidence * 100)}%`} tone="ink" />
            </dd>
          </div>
        )}
      </dl>
      {steps.length > 0 && (
        <ol className="ruled mt-2 border-t border-rule">
          {steps.map((s, i) => (
            <li key={i} className="flex gap-3 py-2">
              <span className="t-num w-5 shrink-0 text-[19px] leading-[1.3]">{i + 1}</span>
              <span className="min-w-0">{s}</span>
            </li>
          ))}
        </ol>
      )}
      {r.compliance && (
        <p className={cn("mt-2 flex items-start gap-2 font-semibold leading-snug", blocked ? "text-laterite" : "text-dhaan")}>
          {blocked ? <ShieldAlert className="mt-0.5 size-5 shrink-0" aria-hidden="true" /> : <ShieldCheck className="mt-0.5 size-5 shrink-0" aria-hidden="true" />}
          <span className="min-w-0">{t(blocked ? "safety_blocked" : "safety_ok")}</span>
        </p>
      )}
    </Shell>
  );
}

function HelplineCard({ h, onOpen }: { h: Helpline; onOpen: () => void }) {
  const { t } = useUi();
  const tel = (n: string) => `tel:${n.replace(/[^\d+]/g, "")}`;
  const lines = (h.national ?? []).slice(0, 3);
  return (
    <Shell label={t("help_title")} link={t("voice_open_help")} onOpen={onOpen}>
      <ul className="ruled mt-1">
        {lines.map((x) => (
          <li key={x.key + x.number}>
            <a href={tel(x.number)} className="flex min-h-12 items-center gap-3 py-2">
              <Phone className="size-5 shrink-0 text-ink-soft" aria-hidden="true" />
              <span className="min-w-0 flex-1">{x.desc}</span>
              <span className="t-num shrink-0 underline decoration-rule decoration-1 underline-offset-4">{x.number}</span>
            </a>
          </li>
        ))}
      </ul>
      {h.kvk && (
        <div className="mt-2 border-t border-rule pt-2">
          <p className="text-[15px] leading-snug text-ink-soft">{t("help_kvk")}</p>
          <p className="font-semibold">{h.kvk.name}</p>
          {h.kvk.phone && (
            <a href={tel(h.kvk.phone)} className="btn btn-line mt-2">
              <Phone className="size-5" aria-hidden="true" />
              <span className="t-num">{h.kvk.phone}</span>
            </a>
          )}
        </div>
      )}
    </Shell>
  );
}
