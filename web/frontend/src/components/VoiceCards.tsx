// Compact cards under a spoken reply (docs/VOICE_API.md `card`): the verdict, the risk or the diagnosis at a glance,
// built from the same pieces as the full sections, each with a link that opens its section with the same pick.
import { Camera, CircleCheck, CloudHail, Hourglass, Phone, ShieldAlert, ShieldCheck, Store } from "lucide-react";
import type { ReactNode } from "react";
import type { Helpline, LossCard, MarketAdvice, ResultData, VoiceCard, WeatherAdvice } from "@/lib/api";
import { adviceSteps, cap, isUncertain, numberFmt, riskCount, verdictText } from "@/lib/text";
import { intlLocale, useUi } from "@/lib/ui";
import { dateSpan, sortedAlerts, threatName, wxText } from "@/lib/weather";
import { cn } from "@/lib/utils";
import { RowArrow } from "./marks";
import { ClaimMessage } from "./ClaimMessage";
import { Gauge } from "./slip-parts";
import { LevelMark, RainStrip } from "./Weather";

export interface CardActions {
  /** open a section with this card's crop and place */
  onOpen: (card: VoiceCard, where: { crop?: string | null; state?: string | null; district?: string | null }) => void;
}

/** `intent` "water" shows the irrigation side of a weather payload (the server sends water as a weather card). */
export function VoiceCardView({ card, where, intent, onOpen, onLossPhoto }: { card: VoiceCard; where: { crop?: string | null; state?: string | null; district?: string | null }; intent?: string; onLossPhoto?: () => void } & CardActions) {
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
    case "loss":
      return <LossHelpCard l={card.data} onOpen={open} onPhoto={onLossPhoto} />;
    case "distress":
      return null; // shown full screen by the Ask screen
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
  const live = m.current?.source === "live";
  const offer = m.offer;
  const markets = (m.markets ?? []).slice(0, 4);
  return (
    <Shell label={`${t("market_title")} · ${cap(m.crop)}${m.district ? ` · ${m.district}` : ""}`} link={t("slip_market_link")} onOpen={onOpen}>
      {live && (
        <span className="mt-1 inline-flex items-center gap-1.5 rounded-full bg-dhaan/15 px-2.5 py-0.5 text-[13px] font-semibold uppercase tracking-wide text-dhaan">
          <span className="rec-dot inline-block size-2 rounded-full bg-dhaan" aria-hidden="true" />
          {t("mk_live")}
        </span>
      )}
      {offer && offer.price > 0 && (
        <div className={cn("mt-2 rounded-md border-l-4 bg-card px-3 py-2", offer.verdict === "fair" ? "border-l-dhaan" : "border-l-laterite")}>
          <p className="font-semibold">{t("of_title", { price: numberFmt(lang, offer.price) })}</p>
          <p className={cn("t-h3", offer.verdict === "fair" ? "text-dhaan" : "text-laterite")}>
            {offer.verdict === "fair"
              ? t("of_fair")
              : offer.verdict === "below_msp"
                ? t("of_below_msp")
                : t("of_low", { gap: numberFmt(lang, Math.abs(offer.gap ?? 0)), pct: numberFmt(lang, Math.abs(offer.pct ?? 0)) })}
          </p>
          {offer.reference != null && <p className="t-num text-[15px] text-ink-soft">{t("of_ref", { price: numberFmt(lang, offer.reference) })}</p>}
        </div>
      )}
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
      {markets.length > 0 && (
        <div className="mt-3 border-t border-rule pt-2">
          <p className="t-label">{t("mk_today")}</p>
          <ul className="ruled mt-1">
            {markets.map((x) => (
              <li key={`${x.market}-${x.district ?? ""}`} className="flex items-baseline justify-between gap-3 py-1.5">
                <span className="min-w-0 truncate">
                  {x.market}
                  {x.district && x.district !== x.market ? <span className="text-ink-soft"> · {x.district}</span> : null}
                </span>
                <span className="t-num shrink-0 font-semibold">₹{numberFmt(lang, x.price)}</span>
              </li>
            ))}
          </ul>
        </div>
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

function LossHelpCard({ l, onOpen, onPhoto }: { l: LossCard; onOpen: () => void; onPhoto?: () => void }) {
  const { t, lang } = useUi();
  const loc = intlLocale(lang);
  const events = (l.events ?? []).slice(0, 3);
  const day = (iso: string) => {
    const d = new Date(iso.length <= 10 ? `${iso}T12:00:00` : iso);
    return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString(loc, { day: "numeric", month: "long" });
  };
  const hours = l.hours_left;
  const helpline = l.helpline || "14447";
  const steps = (l.steps ?? []).slice(0, 5);
  return (
    <Shell label={`${t("ls_title")}${l.place ? ` · ${l.place}` : ""}`} link={t("slip_loss_link")} onOpen={onOpen}>
      {events.length > 0 && (
        <div className="mt-1">
          <p className="t-label">{t("ls_storm")}</p>
          <ul className="mt-1 space-y-1.5">
            {events.map((e, i) => (
              <li key={`${e.date}-${e.kind}-${i}`} className="flex items-start gap-2.5 border-l-4 border-l-laterite pl-3">
                <CloudHail className="mt-0.5 size-5 shrink-0 text-laterite" aria-hidden="true" />
                <span className="min-w-0">
                  <span className="font-semibold">{t(`ls_kind_${e.kind}`)}</span>
                  <span className="t-num text-ink-soft"> · {day(e.date)}</span>
                  {e.value != null && e.unit ? <span className="t-num text-ink-soft"> · {numberFmt(lang, e.value)} {e.unit}</span> : null}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {hours != null && (
        <p className={cn("mt-3 flex items-center gap-2.5 font-semibold", hours > 0 ? "text-laterite" : "text-ink-soft")}>
          <Hourglass className="size-5 shrink-0" aria-hidden="true" />
          <span>{hours > 0 ? t("ls_hours_left", { h: numberFmt(lang, Math.max(1, Math.round(hours))) }) : t("ls_late")}</span>
        </p>
      )}
      {l.claim?.id && <p className="t-num mt-1 text-[15px] text-ink-soft">{t("ls_claim", { id: l.claim.id })}</p>}
      {onPhoto && (
        <button type="button" className="btn btn-primary mt-3 min-h-14 w-full text-[18px]" onClick={onPhoto}>
          <Camera className="size-6" aria-hidden="true" />
          <span>{t("ls_upload")}</span>
        </button>
      )}
      <a href={`tel:${helpline.replace(/[^\d+]/g, "")}`} className="btn btn-line mt-2 w-full">
        <Phone className="size-5" aria-hidden="true" />
        <span>{t("ls_call")}</span>
      </a>
      {l.intimation && <ClaimMessage m={l.intimation} />}
      {steps.length > 0 && (
        <div className="mt-3 border-t border-rule pt-2">
          <p className="t-label">{t("ls_steps")}</p>
          <ol className="ruled mt-1">
            {steps.map((s, i) => (
              <li key={i} className="flex gap-3 py-1.5">
                <span className="t-num w-5 shrink-0">{i + 1}</span>
                <span className="min-w-0">{s}</span>
              </li>
            ))}
          </ol>
        </div>
      )}
    </Shell>
  );
}
