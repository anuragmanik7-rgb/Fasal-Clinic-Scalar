import { Camera, FileDown, Hand, Minus, Pause, Play, RotateCcw, Scan, Sun, TrendingDown, TrendingUp, ZoomIn } from "lucide-react";
import { forwardRef, useRef, useState, type ReactNode } from "react";
import type { Compliance, LossRecord, Market, MarketAdvice, ResultData, Weather, WeatherAdvice } from "@/lib/api";
import { hrefFor } from "@/lib/route";
import { REPORT_BY_FORMAT, adviceSteps, cap, formatDate, isUncertain, numberFmt, riskCount, verdictText, violationName } from "@/lib/text";
import { intlLocale, useUi } from "@/lib/ui";
import { cn } from "@/lib/utils";
import { RowArrow, Working } from "./marks";
import { KISAN_NUMBER, KISAN_TEL } from "./Header";
import { Gauge, Row } from "./slip-parts";
import { dateSpan, sortedAlerts, threatName } from "@/lib/weather";
import { LevelMark } from "./Weather";

interface Props {
  result: ResultData;
  at: Date;
  onNew: () => void;
  onRetake: () => void;
}

/** The printed advice slip: perforated top edge, ruled rows, one rubber-stamp seal. */
export const ResultSlip = forwardRef<HTMLElement, Props>(function ResultSlip({ result: r, at, onNew, onRetake }, ref) {
  const { t } = useUi();
  const lang = r.lang || "en";
  const loc = intlLocale(lang);
  const uncertain = isUncertain(r);
  const d = r.diagnosis;
  const steps = adviceSteps(r);
  const stamp = new Intl.DateTimeFormat(loc, { dateStyle: "medium", timeStyle: "short" }).format(at);
  const wx = r.weather_advice?.available ? r.weather_advice : null;
  const lines = [wx, r.market_advice, r.loss_record].filter(Boolean).length;

  return (
    <section ref={ref} id="slip" lang={lang} aria-labelledby="slip-title" className="slip slip-in scroll-mt-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-5 pb-3 pt-4 md:px-8">
        <h2 id="slip-title" className="t-h3">
          {t("result_title")}
        </h2>
        <p className="t-num text-[15px] text-ink-soft">{stamp}</p>
      </div>

      <div className="grid grid-cols-1 border-t border-rule lg:grid-cols-12">
        {/* ── A: what it is ─────────────────────────────── */}
        <div className="min-w-0 px-5 py-5 md:px-8 lg:col-span-4 lg:border-r lg:border-rule">
          {!uncertain && d ? (
            <>
              <p className="t-label text-ink-soft">{t("diagnosis")}</p>
              <p className="t-display-s mt-1">{d.name}</p>
            </>
          ) : (
            <>
              <p className="t-display-s">{t("uncertain_title")}</p>
              {d?.invalid_image ? (
                r.treatment && <p className="mt-3">{r.treatment}</p>
              ) : (
                d?.name && <p className="mt-2 text-ink-soft">{d.name}</p>
              )}
            </>
          )}

          <dl className="ruled mt-4 border-y border-rule">
            {r.crop && (
              <Row label={t("crop")}>
                <span className="font-semibold">{cap(r.crop)}</span>
              </Row>
            )}
            {d && !d.invalid_image && d.confidence > 0 && (
              <Row label={t("confidence")}>
                <Gauge value={d.confidence * 100} label={`${numberFmt(lang, d.confidence * 100)}%`} tone="ink" />
              </Row>
            )}
            {!uncertain && r.health && (
              <>
                <Row label={t("health_now")}>
                  <Gauge value={r.health.before} label={numberFmt(lang, r.health.before)} tone="soft" />
                </Row>
                <Row label={t("health_after")}>
                  <Gauge value={r.health.after} label={numberFmt(lang, r.health.after)} tone="dhaan" />
                </Row>
              </>
            )}
          </dl>

          {uncertain && <Tips />}

          {r.compliance && <Seal compliance={r.compliance} at={at} lang={lang} />}
        </div>

        {/* ── B: what to do ─────────────────────────────── */}
        <div className="min-w-0 border-t border-rule px-5 py-5 md:px-8 lg:col-span-5 lg:border-r lg:border-t-0">
          {steps.length > 0 && (
            <>
              <h3 className="t-h3">{t("treatment")}</h3>
              <ol className="ruled mt-2">
                {steps.map((s, i) => (
                  <li key={i} className="flex gap-4 py-3">
                    <span className="t-num w-7 shrink-0 text-[24px] leading-[1.15] text-ink" style={{ fontStretch: "75%" }}>
                      {i + 1}
                    </span>
                    <span className="min-w-0 pt-0.5">{s}</span>
                  </li>
                ))}
              </ol>
            </>
          )}
          {hasWeather(r.weather) && <WeatherRow w={r.weather!} lang={lang} />}
          {!r.market_advice && r.market?.modal_price != null && <MarketRow m={r.market} lang={lang} />}

          {(r.audio_url || r.pdf_url) && (
            <div className="mt-5 flex flex-col gap-3 border-t border-rule pt-5">
              {r.audio_url && <Listen src={r.audio_url} lang={lang} />}
              {r.pdf_url && (
                <a href={r.pdf_url} download className="btn btn-line self-start">
                  <FileDown className="size-5" aria-hidden="true" />
                  <span>{t("report")}</span>
                </a>
              )}
            </div>
          )}
        </div>

        {/* ── Weather, Sell or wait and the crop-loss record: one line each, linking to their sections ── */}
        {lines > 0 && (
          <div className={cn("grid min-w-0 grid-cols-1 border-t border-rule lg:col-span-12", COLS[lines])}>
            {wx && <WeatherLine w={wx} crop={r.crop} lang={lang} />}
            {r.market_advice && <MarketLine m={r.market_advice} lang={lang} first={!wx} />}
            {r.loss_record && <LossLine rec={r.loss_record} lang={lang} first={!wx && !r.market_advice} />}
          </div>
        )}

        {/* ── C: ask, or start again (last on phones, top right on desktop) ── */}
        <div className="flex min-w-0 flex-col gap-5 border-t border-rule px-5 py-5 md:px-8 lg:col-span-3 lg:col-start-10 lg:row-start-1 lg:border-t-0">
          <Followup context={r} lang={lang} />
          <div className="mt-auto flex flex-col gap-2">
            {uncertain && (
              <button type="button" className="btn btn-primary" onClick={onRetake}>
                <Camera className="size-5" aria-hidden="true" />
                <span>{t(r.has_image ? "photo_change" : "photo_cta")}</span>
              </button>
            )}
            <button type="button" className="btn btn-line" onClick={onNew}>
              <RotateCcw className="size-5" aria-hidden="true" />
              <span>{t("new_check")}</span>
            </button>
          </div>
        </div>
      </div>
    </section>
  );
});

function Tips() {
  const { t } = useUi();
  const tips: [ReactNode, string][] = [
    [<Sun key="l" className="size-5" aria-hidden="true" />, t("tip_light")],
    [<Scan key="c" className="size-5" aria-hidden="true" />, t("tip_close")],
    [<Hand key="s" className="size-5" aria-hidden="true" />, t("tip_steady")],
    [<ZoomIn key="p" className="size-5" aria-hidden="true" />, t("tip_spots")],
  ];
  return (
    <ul className="mt-4 grid grid-cols-1 gap-x-4 gap-y-3 sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
      {tips.map(([icon, word]) => (
        <li key={word} className="flex items-start gap-2.5">
          <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full border-[1.5px] border-ink/70">{icon}</span>
          <span className="t-label min-w-0 pt-1">{word}</span>
        </li>
      ))}
    </ul>
  );
}

/* ── The compliance seal ───────────────────────────────────────────── */
function Seal({ compliance: c, at, lang }: { compliance: Compliance; at: Date; lang: string }) {
  const { t } = useUi();
  const blocked = !c.allowed;
  const names = (c.violations ?? []).map(violationName).filter(Boolean);
  const day = new Intl.DateTimeFormat(intlLocale(lang), { day: "numeric", month: "short", year: "numeric" }).format(at);
  const ring = `${t("brand")} · ${day} · CIB&RC · `;
  const alt = (forName: string) => c.alternatives?.find((a) => a.for?.toLowerCase() === forName.toLowerCase());
  return (
    <div className="mt-5 flex items-start gap-4">
      <svg
        viewBox="0 0 120 120"
        width="112"
        height="112"
        role="img"
        aria-label={t(blocked ? "safety_blocked" : "safety_ok")}
        className="seal stamp-in shrink-0 -rotate-[8deg]"
        data-blocked={blocked}
      >
        <defs>
          <filter id="seal-ink" x="-10%" y="-10%" width="120%" height="120%">
            <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="2" seed="7" result="n" />
            <feDisplacementMap in="SourceGraphic" in2="n" scale="2.4" />
          </filter>
          <path id="seal-ring" d="M60,60 m-45,0 a45,45 0 1,1 90,0 a45,45 0 1,1 -90,0" />
        </defs>
        <g filter="url(#seal-ink)" fill="none" stroke="currentColor" opacity="0.92">
          <circle cx="60" cy="60" r="56" strokeWidth="3.2" />
          <circle cx="60" cy="60" r="52" strokeWidth="1" />
          <circle cx="60" cy="60" r="35" strokeWidth="1.6" />
          <text fill="currentColor" stroke="none" fontSize="10.5" fontWeight="600" letterSpacing="0.6" style={{ fontStretch: "87.5%" }}>
            <textPath href="#seal-ring" textLength="276" lengthAdjust="spacing">
              {ring}
            </textPath>
          </text>
          {blocked ? (
            <path d="M47 47l26 26M73 47L47 73" strokeWidth="7" strokeLinecap="round" />
          ) : (
            <path d="M44 61l11 11 22-24" strokeWidth="7" strokeLinecap="round" strokeLinejoin="round" />
          )}
        </g>
      </svg>
      <div className="min-w-0 pt-2">
        <p className={cn("font-semibold leading-snug", blocked ? "text-laterite" : "text-dhaan")}>
          {t(blocked ? "safety_blocked" : "safety_ok")}
        </p>
        {blocked && names.length > 0 && (
          <ul className="mt-2 space-y-1.5">
            {names.map((n) => {
              const a = alt(n);
              const v = c.violations.find((x) => typeof x !== "string" && x.name === n);
              const reason = v && typeof v !== "string" ? v.reason : undefined;
              return (
                <li key={n} className="text-[15px] leading-snug">
                  <span className="flex flex-wrap items-center gap-x-2">
                    <s className="font-semibold decoration-laterite decoration-2">{n}</s>
                    {a && (
                      <>
                        <RowArrow className="text-ink-soft" />
                        <span className="font-semibold">{a.name}</span>
                      </>
                    )}
                  </span>
                  {reason && <span className="block text-ink-soft">{reason}</span>}
                </li>
              );
            })}
          </ul>
        )}
        <p className="mt-2 text-[15px] leading-snug text-ink-soft">{t("safety_note")}</p>
      </div>
    </div>
  );
}

/* ── The two summary lines ─────────────────────────────────────────── */
function SectionLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} className="btn btn-line mt-3 self-start text-left">
      <span>{children}</span>
      <RowArrow />
    </a>
  );
}

const COLS: Record<number, string> = { 1: "", 2: "lg:grid-cols-2", 3: "lg:grid-cols-3" };
const NEXT_CELL = "border-t border-rule lg:border-l lg:border-t-0";

function WeatherLine({ w, crop, lang }: { w: WeatherAdvice; crop: string | null; lang: string }) {
  const { t } = useUi();
  const alerts = sortedAlerts(w);
  const top = alerts[0];
  return (
    <div className="flex min-w-0 flex-col px-5 py-5 md:px-8">
      <p className="text-[15px] leading-snug text-ink-soft">{t("nav_weather")}</p>
      {top ? (
        <>
          <p className="t-h2 mt-0.5">{riskCount(t, alerts.length, lang)}</p>
          <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5">
            <span className="font-semibold">{threatName(t, top.threat)}</span>
            <LevelMark level={top.level} />
            <span className="t-num text-[15px] text-ink-soft">{dateSpan(intlLocale(lang), top.from, top.to)}</span>
          </p>
        </>
      ) : (
        <p className="t-h3 mt-0.5">{t("alerts_none", { crop: cap(crop ?? "") })}</p>
      )}
      <SectionLink href={hrefFor("weather")}>{t("slip_weather_link")}</SectionLink>
    </div>
  );
}

function MarketLine({ m, lang, first }: { m: MarketAdvice; lang: string; first: boolean }) {
  const { t } = useUi();
  const price = m.current?.price;
  return (
    <div className={cn("flex min-w-0 flex-col px-5 py-5 md:px-8", !first && NEXT_CELL)}>
      <p className="text-[15px] leading-snug text-ink-soft">{t("market_title")}</p>
      <p className="t-h2 mt-0.5">{m.advice === "no_data" || !m.current ? t("advice_no_data") : verdictText(t, m, lang)}</p>
      {price != null && (
        <p className="mt-1 flex flex-wrap items-baseline gap-x-2">
          <span className="text-[15px] text-ink-soft">{t("price_now")}</span>
          <span className="t-num text-[21px] leading-tight">₹{numberFmt(lang, price)}</span>
          <span className="text-[15px] text-ink-soft">{t("per_quintal")}</span>
        </p>
      )}
      <SectionLink href={hrefFor("market")}>{t("slip_market_link")}</SectionLink>
    </div>
  );
}

/** The record stub, folded to its number and deadline. A dotted edge, as torn from the slip. */
function LossLine({ rec, lang, first }: { rec: LossRecord; lang: string; first: boolean }) {
  const { t } = useUi();
  const [now] = useState(Date.now);
  const late = new Date(rec.report_by).getTime() <= now;
  return (
    <div
      className={cn(
        "flex min-w-0 flex-col px-5 py-5 md:px-8",
        !first && "border-t-2 border-dotted border-field/60 lg:border-l-2 lg:border-t-0",
      )}
    >
      <p className="text-[15px] leading-snug text-ink-soft">{t("loss_title")}</p>
      <p className="t-num t-h3 mt-0.5" lang="en">
        {rec.record_id}
      </p>
      <p className="mt-1 flex flex-wrap items-baseline gap-x-2">
        <span className="text-[15px] text-ink-soft">{t("loss_report_by")}</span>
        <span className={cn("t-num font-semibold", late && "text-laterite")}>{formatDate(intlLocale(lang), rec.report_by, REPORT_BY_FORMAT)}</span>
      </p>
      <SectionLink href={hrefFor("loss")}>{t("slip_loss_link")}</SectionLink>
    </div>
  );
}

/* ── Weather and mandi rows ─────────────────────────────────────────── */
function hasWeather(w: Weather | null): boolean {
  return !!w && [w.temp_c, w.rain_mm, w.humidity, w.wind_speed].some((v) => v != null);
}

function WeatherRow({ w, lang }: { w: Weather; lang: string }) {
  const { t } = useUi();
  const cells: [string, string, string][] = [];
  if (w.temp_c != null) cells.push([t("w_temp"), numberFmt(lang, w.temp_c, 1), "°C"]);
  if (w.rain_mm != null) cells.push([t("w_rain"), numberFmt(lang, w.rain_mm, 1), "mm"]);
  if (w.humidity != null) cells.push([t("w_humidity"), numberFmt(lang, w.humidity), "%"]);
  if (w.wind_speed != null) cells.push([t("w_wind"), numberFmt(lang, w.wind_speed, 1), "km/h"]);
  return (
    <div className="mt-5 border-t border-rule pt-4">
      <h3 className="t-label text-ink-soft">{t("weather")}</h3>
      <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4">
        {cells.map(([label, value, unit]) => (
          <div key={label} className="min-w-0">
            <dd className="t-num text-[24px] leading-tight">
              {value}
              <span className="ml-0.5 text-[15px] font-medium text-ink-soft">{unit}</span>
            </dd>
            <dt className="text-[15px] leading-snug text-ink-soft">{label}</dt>
          </div>
        ))}
      </dl>
      {w.desc && <p className="mt-2 text-[15px] text-ink-soft">{w.desc}</p>}
    </div>
  );
}

function MarketRow({ m, lang }: { m: Market; lang: string }) {
  const { t } = useUi();
  const trend = m.trend ?? null;
  const TrendIcon = trend === "up" ? TrendingUp : trend === "down" ? TrendingDown : Minus;
  return (
    <div className="mt-5 border-t border-rule pt-4">
      <h3 className="t-label text-ink-soft">{t("market")}</h3>
      <p className="mt-1 flex flex-wrap items-baseline gap-x-2">
        <span className="t-num text-[28px] leading-tight">₹{numberFmt(lang, m.modal_price!)}</span>
        <span className="text-[15px] text-ink-soft">{t("per_quintal")}</span>
      </p>
      <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[15px]">
        {m.mandi && (
          <span>
            {m.mandi}
            {m.distance_km != null && <span className="t-num text-ink-soft"> · {numberFmt(lang, m.distance_km)} km</span>}
          </span>
        )}
        {trend && (
          <span className="inline-flex items-center gap-1.5">
            <TrendIcon className="size-[18px]" aria-hidden="true" />
            {t(`trend_${trend}`)}
          </span>
        )}
        {m.msp != null && <span className="t-num text-ink-soft">MSP ₹{numberFmt(lang, m.msp)}</span>}
      </p>
    </div>
  );
}

/* ── Listen: a custom play/pause control ───────────────────────────── */
function Listen({ src, lang }: { src: string; lang: string }) {
  const { t } = useUi();
  const audio = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [pos, setPos] = useState(0);
  const [dur, setDur] = useState(0);
  const [failed, setFailed] = useState(false);
  const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  const toggle = () => {
    const a = audio.current;
    if (!a) return;
    if (a.paused) a.play().catch(() => setFailed(true));
    else a.pause();
  };
  if (failed) return null;
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <audio
        ref={audio}
        src={src}
        preload="metadata"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => {
          setPlaying(false);
          setPos(0);
        }}
        onTimeUpdate={(e) => setPos(e.currentTarget.currentTime)}
        onLoadedMetadata={(e) => setDur(Number.isFinite(e.currentTarget.duration) ? e.currentTarget.duration : 0)}
        onError={() => setFailed(true)}
      />
      <button type="button" className="btn btn-line min-w-[8.5rem]" onClick={toggle} aria-pressed={playing}>
        {playing ? <Pause className="size-5 fill-current" aria-hidden="true" /> : <Play className="size-5 fill-current" aria-hidden="true" />}
        <span>{playing ? t("pause") : t("listen")}</span>
      </button>
      <span className="flex min-w-[10rem] flex-1 items-center gap-3">
        <span className="relative h-1.5 flex-1 overflow-hidden rounded-full bg-rule" aria-hidden="true">
          <span className="absolute inset-y-0 left-0 bg-ink" style={{ width: dur ? `${(pos / dur) * 100}%` : "0%" }} />
        </span>
        <span className="t-num text-[15px] text-ink-soft" lang="en">
          {clock(pos)} / {dur ? clock(dur) : "–:––"}
        </span>
      </span>
      <span className="sr-only" lang={lang} />
    </div>
  );
}

/* ── Follow-up question ─────────────────────────────────────────────── */
function Followup({ context, lang }: { context: ResultData; lang: string }) {
  const { t, backend } = useUi();
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [off, setOff] = useState(false);
  const [items, setItems] = useState<{ q: string; a: string | null }[]>([]);

  const ask = async () => {
    const question = q.trim();
    if (!question || busy) return;
    setBusy(true);
    try {
      const res = await backend.followup(question, lang, context);
      if (!res.available) setOff(true);
      else setItems((xs) => [...xs, { q: question, a: res.error ? null : res.answer }]);
      setQ("");
    } catch {
      setItems((xs) => [...xs, { q: question, a: null }]);
    } finally {
      setBusy(false);
    }
  };

  if (off) {
    return (
      <div>
        <h3 className="t-h3">{t("followup_title")}</h3>
        <p className="mt-2 text-ink-soft">{t("followup_unavailable")}</p>
        <a href={KISAN_TEL} className="btn btn-line mt-3">
          <span>{t("helpline_short")}</span>
          <span className="t-num">{KISAN_NUMBER}</span>
        </a>
      </div>
    );
  }

  return (
    <div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void ask();
        }}
      >
        <label htmlFor="followup" className="t-h3 block">
          {t("followup_title")}
        </label>
        <textarea
          id="followup"
          rows={3}
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void ask();
            }
          }}
          placeholder={t("followup_placeholder")}
          className="field mt-2 block resize-y"
        />
        <button type="submit" className="btn btn-line mt-2 w-full" disabled={busy || !q.trim()}>
          {busy && <Working />}
          <span>{t("followup_send")}</span>
        </button>
      </form>
      {items.length > 0 && (
        <ul className="ruled mt-4 border-t border-rule" aria-live="polite">
          {items.map((it, i) => (
            <li key={i} className="py-3">
              <p className="text-[15px] leading-snug text-ink-soft">{it.q}</p>
              <p className={cn("mt-1", !it.a && "text-ink-soft")}>{it.a ?? t("error_generic")}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
