// "Weather & water": risk alerts for the crop, the rain outlook, and when to water (docs/WEATHER_AND_WATER.md §7).
// The rain strip is hand-written SVG in the chart's tokens: ink bars on a hairline baseline, every day labelled,
// laterite only for an IMD "heavy" day; chance of rain as a small meter under each day.
import { CircleCheck, CloudRain, Droplet, Eye, Info, Minus, SunDim, TriangleAlert } from "lucide-react";
import { Fragment, useEffect, useState, type Ref } from "react";
import type { DeviceFix, Soil, Stage, WeatherAdvice, WxAlert, WxDay } from "@/lib/api";
import { cap, formatDate, numberFmt, parseDay, rainVsNormal, riskCount } from "@/lib/text";
import { intlLocale, store, useUi } from "@/lib/ui";
import { SOILS, STAGES, WEATHER_CROPS, dateSpan, seedFor, shortDay, sortedAlerts, threatName, weatherKey, wxText, answers, type WeatherPick } from "@/lib/weather";
import { cn } from "@/lib/utils";
import { SelectField } from "./AdviceForm";
import { RowArrow, Working } from "./marks";

export function LevelMark({ level }: { level: WxAlert["level"] }) {
  const { t } = useUi();
  const high = level === "high";
  const Icon = high ? TriangleAlert : Eye;
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-[15px] font-semibold", high ? "text-laterite" : "text-ink")}>
      <Icon className={cn("size-[18px] shrink-0", high ? "text-laterite" : "text-haldi")} aria-hidden="true" />
      {t(high ? "alert_level_high" : "alert_level_medium")}
    </span>
  );
}

/* ── the section ─────────────────────────────────────────────────────── */
import { PickPlace } from "@/components/PickPlace";

export function WeatherSection(props: {
  pick: WeatherPick;
  onPick: (p: WeatherPick) => void;
  seed: WeatherAdvice | null | undefined;
  fix: DeviceFix | null;
  headingRef: Ref<HTMLHeadingElement>;
  /** an answer arrived (the tab badge reads it) */
  onAnswer: () => void;
}) {
  const { pick, onPick, seed, fix, headingRef, onAnswer } = props;
  const { t, lang, meta, backend } = useUi();
  const fromSeed = seedFor(pick, seed);
  const key = fromSeed ? "" : weatherKey(pick, lang, fix);
  const [, setVersion] = useState(0);
  const [last, setLast] = useState<WeatherAdvice | null>(null);
  useEffect(() => {
    if (!key || answers.has(key)) return;
    const ctrl = new AbortController();
    backend
      .weatherAdvice({ ...pick, lang, lat: fix?.lat, lon: fix?.lon }, ctrl.signal)
      .then((w) => {
        answers.set(key, w);
        setLast(w);
        setVersion((v) => v + 1);
        onAnswer();
      })
      .catch(() => {
        if (ctrl.signal.aborted) return;
        answers.set(key, null);
        setVersion((v) => v + 1);
      });
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the key stands for the pick, the language and the fix
  }, [backend, key]);

  const answer = fromSeed ?? (key ? answers.get(key) : undefined); // undefined while it loads
  const loading = !!key && answer === undefined;
  const w = answer === undefined ? last : (answer ?? { available: false });
  const crops = WEATHER_CROPS.includes(pick.crop) ? WEATHER_CROPS : [pick.crop, ...WEATHER_CROPS];

  return (
    <section aria-labelledby="sec-weather" className="pt-6 lg:pt-10">
      <h1 id="sec-weather" ref={headingRef} tabIndex={-1} className="t-display focus-quiet">
        {t("nav_weather")}
      </h1>
      <div className="mt-6 grid max-w-3xl grid-cols-1 gap-3 sm:grid-cols-3">
        <SelectField
          id="wx-crop"
          label={t("crop")}
          value={pick.crop}
          options={crops}
          optionLabel={cap}
          lang="en"
          onChange={(c) => {
            store("agribloom.crop", c);
            onPick({ ...pick, crop: c });
          }}
        />
        <SelectField id="wx-state" label={t("state")} value={pick.state} options={Object.keys(meta.states)} onChange={(s) => onPick({ ...pick, state: s, district: meta.states[s]?.[0] ?? "" })} />
        <SelectField id="wx-district" label={t("district")} value={pick.district} options={meta.states[pick.state] ?? []} onChange={(d) => onPick({ ...pick, district: d })} />
      </div>

      {!(pick.state && pick.district) && <PickPlace />}
      {pick.state && pick.district && (
        <div className="mt-8" aria-busy={loading}>
          {!w ? (
            <p className="flex items-center gap-3 text-ink-soft">
              <Working />
              <span>{t("state_working")}</span>
            </p>
          ) : !w.available ? (
            <p className="flex max-w-2xl items-start gap-3 rounded-md border border-rule bg-card px-5 py-5">
              <Info className="mt-1 size-5 shrink-0 text-ink-soft" aria-hidden="true" />
              <span className="t-h3">{t("weather_unavailable")}</span>
            </p>
          ) : (
            <div className={cn("grid grid-cols-1 gap-6 transition-opacity duration-200 lg:grid-cols-12", loading && "opacity-60")}>
              <Alerts w={w} crop={pick.crop} />
              <div className="min-w-0 rounded-md border border-rule bg-card px-5 py-5 md:px-7 md:py-6 lg:col-span-7">
                <Rain w={w} />
              </div>
              <div className="min-w-0 rounded-md border border-rule bg-card px-5 py-5 md:px-7 md:py-6 lg:col-span-5">
                <Water w={w} pick={pick} onPick={onPick} />
              </div>
              {w.as_of && Date.now() - new Date(w.as_of).getTime() < 3 * 3600e3 && (
                <p className="text-[15px] leading-snug text-ink-soft lg:col-span-12">
                  {t("weather_source_note", { time: formatDate(intlLocale(lang), w.as_of, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) })}
                </p>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}

/* ── Risk alerts ─────────────────────────────────────────────────────── */
function Alerts({ w, crop }: { w: WeatherAdvice; crop: string }) {
  const { t, lang } = useUi();
  const loc = intlLocale(lang);
  const alerts = sortedAlerts(w);
  return (
    <section aria-labelledby="wx-alerts" className="min-w-0 lg:col-span-12">
      <div className="flex flex-wrap items-baseline gap-x-3">
        <h2 id="wx-alerts" className="t-h2">
          {t("alerts_title")}
        </h2>
        {alerts.length > 0 && <span className="t-h3 text-ink-soft">{riskCount(t, alerts.length, lang)}</span>}
      </div>
      {alerts.length === 0 ? (
        <p className="mt-3 flex items-start gap-3 rounded-md border border-rule bg-card px-5 py-4">
          <CircleCheck className="mt-0.5 size-6 shrink-0 text-dhaan" aria-hidden="true" />
          <span className="t-h3">{t("alerts_none", { crop: cap(crop) })}</span>
        </p>
      ) : (
        <ul className="mt-3 grid grid-cols-1 gap-3 lg:grid-cols-2">
          {alerts.map((a) => {
            const action = wxText(t, a.action, lang);
            const reasons = (a.reasons ?? []).map((r) => wxText(t, r, lang)).filter(Boolean);
            return (
              <li
                key={a.id}
                className={cn("min-w-0 rounded-md border border-l-4 border-rule bg-card px-5 py-4", a.level === "high" ? "border-l-laterite" : "border-l-haldi")}
              >
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <LevelMark level={a.level} />
                  <span className="t-num text-[15px] font-medium text-ink-soft">{dateSpan(loc, a.from, a.to)}</span>
                </div>
                <p className="t-h3 mt-1">{threatName(t, a.threat)}</p>
                {reasons.map((r) => (
                  <p key={r} className="text-[15px] leading-snug text-ink-soft">
                    {r}
                  </p>
                ))}
                {action && (
                  <p className="mt-2 flex items-start gap-2.5 border-t border-rule pt-2">
                    <RowArrow className="mt-[0.55em] text-ink-soft" />
                    <span className="min-w-0 font-medium">{action}</span>
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

/* ── Rain outlook ────────────────────────────────────────────────────── */
const PROBLEM = new Set(["deficient", "large_deficient", "large_excess"]);

function Rain({ w }: { w: WeatherAdvice }) {
  const { t, lang } = useUi();
  const r = w.rain;
  const days = (w.days ?? []).slice(0, 7);
  const past = r?.past30_mm ?? null;
  const normal = r?.normal30_mm ?? null;
  const top = Math.max(past ?? 0, normal ?? 0, 1);
  const cat = r?.category ?? null;
  const advice = (r?.advice ?? []).map((a) => wxText(t, a, lang)).filter(Boolean);
  return (
    <section aria-labelledby="wx-rain" className="min-w-0">
      <h2 id="wx-rain" className="t-h2">
        {t("rain_title")}
      </h2>
      {days.length > 0 && (
        <>
          <p className="t-label mt-3">{t("rain_next7")}</p>
          <RainStrip days={days} />
        </>
      )}

      {past != null && normal != null && (
        <div className="mt-6 border-t border-rule pt-4">
          {/* one grid, so the label column fits the longest label in any language and the bars line up */}
          <dl className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-2">
            {[
              [t("rain_past30"), past, "bg-ink"],
              [t("rain_normal"), normal, "bg-ink/25"],
            ].map(([label, mm, tone]) => (
              <Fragment key={String(label)}>
                <dt className="max-w-[9rem] text-[15px] leading-snug text-ink-soft">{label}</dt>
                <dd className="h-3 overflow-hidden rounded-r-[4px]" aria-hidden="true">
                  <span className={cn("block h-full rounded-r-[4px]", tone as string)} style={{ width: `${Math.max(1.5, ((mm as number) / top) * 100)}%` }} />
                </dd>
                <dd className="t-num text-[17px]">{numberFmt(lang, mm as number)} mm</dd>
              </Fragment>
            ))}
          </dl>
          {r?.departure_pct != null && (
            <p className="mt-2 text-[17px]">
              {cat && <span className={cn("font-semibold", PROBLEM.has(cat) ? "text-laterite" : "text-ink")}>{t(`rain_cat_${cat}`)}</span>}
              {cat && <span className="text-ink-soft"> · </span>}
              <span className="t-num font-normal">{rainVsNormal(t, r.departure_pct, lang)}</span>
            </p>
          )}
        </div>
      )}

      {r?.dry_spell && (
        <div className="mt-5 rounded-md border border-l-4 border-rule border-l-laterite px-4 py-4">
          <p className="t-h3 flex items-center gap-2">
            <SunDim className="size-5 shrink-0 text-laterite" aria-hidden="true" />
            {t("dry_spell_title")}
          </p>
          {advice.length > 0 && (
            <ul className="mt-2 space-y-1.5">
              {advice.map((a) => (
                <li key={a} className="flex gap-3">
                  <span aria-hidden="true" className="mt-[0.8em] h-[1.5px] w-3 shrink-0 bg-ink-soft" />
                  <span className="min-w-0">{a}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}

/** Seven days of rain: ink bars on a hairline baseline, the mm on every bar (so no axis), the chance of rain as a small
 *  meter below. Columns are an HTML grid and each bar is a fixed-width SVG, so nothing depends on measuring the width. */
export function RainStrip({ days }: { days: WxDay[] }) {
  const { t, lang } = useUi();
  const loc = intlLocale(lang);
  const n = days.length;
  // tallest bar; a week without rain keeps only a short strip of zeros
  const PH = days.some((d) => d.rain_mm > 0) ? 112 : 12;
  const BW = 20; // bar width, px
  const top = Math.max(10, ...days.map((d) => d.rain_mm));
  const wd = new Intl.DateTimeFormat(loc, { weekday: "short" });
  const dd = new Intl.DateTimeFormat(loc, { day: "numeric" });
  const cols = { gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))` };
  const summary = days.map((d) => `${shortDay(loc, d.date)}: ${numberFmt(lang, d.rain_mm, 1)} mm${d.rain_chance != null ? `, ${numberFmt(lang, d.rain_chance)}%` : ""}`).join("; ");
  return (
    <figure className="mt-2 min-w-0" role="img" aria-label={`${t("rain_next7")}: ${summary}`}>
      <ol className="grid border-b border-field/70" style={{ ...cols, height: PH + 22 }} aria-hidden="true">
        {days.map((d) => {
          const h = Math.round((d.rain_mm / top) * PH);
          const r = Math.min(4, h / 2);
          return (
            <li key={d.date} className="flex min-w-0 flex-col items-center justify-end">
              <span className={cn("t-num mb-1 text-[13px] font-semibold leading-none", d.rain_mm > 0 ? "text-ink" : "text-ink-soft")}>
                {numberFmt(lang, d.rain_mm, d.rain_mm > 0 && d.rain_mm < 10 ? 1 : 0)}
              </span>
              {h > 0 && (
                <svg width={BW} height={h} viewBox={`0 0 ${BW} ${h}`} className="block shrink-0">
                  <path
                    d={`M0,${h}V${r}Q0,0 ${r},0H${BW - r}Q${BW},0 ${BW},${r}V${h}Z`}
                    className={d.rain_mm >= 64.5 ? "fill-laterite" : "fill-ink"}
                  />
                </svg>
              )}
            </li>
          );
        })}
      </ol>
      {/* the days, and the chance of rain as a meter */}
      <ol className="grid" style={cols} aria-hidden="true">
        {days.map((d) => {
          const p = parseDay(d.date);
          const c = Math.max(0, Math.min(100, d.rain_chance ?? 0));
          return (
            <li key={d.date} className="flex min-w-0 flex-col items-center pt-1.5 text-center">
              <span className="text-[13px] font-medium leading-tight text-ink">{p ? wd.format(p.date) : ""}</span>
              <span className="t-num text-[13px] leading-tight text-ink-soft">{p ? dd.format(p.date) : ""}</span>
              {d.rain_chance != null && (
                <>
                  <span className="relative mt-2 h-1.5 w-[70%] max-w-9 overflow-hidden rounded-full bg-rule">
                    <span className="absolute inset-y-0 left-0 rounded-full bg-ink-soft" style={{ width: `${c}%` }} />
                  </span>
                  <span className="t-num mt-1 text-[12px] leading-tight text-ink-soft">{numberFmt(lang, c)}%</span>
                </>
              )}
            </li>
          );
        })}
      </ol>
      <figcaption className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[14px] leading-snug text-ink-soft">
        <span className="inline-flex items-center gap-2">
          <span aria-hidden="true" className="h-3 w-2.5 rounded-t-[3px] bg-ink" />
          mm
        </span>
        <span className="inline-flex items-center gap-2">
          <span aria-hidden="true" className="relative h-1.5 w-6 overflow-hidden rounded-full bg-rule">
            <span className="absolute inset-y-0 left-0 w-3/5 rounded-full bg-ink-soft" />
          </span>
          {t("rain_chance")}
        </span>
      </figcaption>
    </figure>
  );
}

/* ── When to water ───────────────────────────────────────────────────── */
function Water({ w, pick, onPick }: { w: WeatherAdvice; pick: WeatherPick; onPick: (p: WeatherPick) => void }) {
  const { t, lang } = useUi();
  const loc = intlLocale(lang);
  const ir = w.irrigation;
  const plan = (ir?.plan ?? []).slice(0, 7);
  const nextDate = ir?.next?.date;
  const summary = wxText(t, ir?.summary, lang);
  const wd = new Intl.DateTimeFormat(loc, { weekday: "short" });
  const dd = new Intl.DateTimeFormat(loc, { day: "numeric" });
  return (
    <section aria-labelledby="wx-water" className="min-w-0">
      <h2 id="wx-water" className="t-h2">
        {t("water_title")}
      </h2>
      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
        <SelectField
          id="wx-soil"
          label={t("soil_label")}
          value={pick.soil}
          options={SOILS}
          optionLabel={(o) => t(`soil_${o}`)}
          onChange={(v) => {
            store("agribloom.soil", v);
            onPick({ ...pick, soil: (v || "loam") as Soil });
          }}
        />
        <SelectField id="wx-stage" label={t("stage_label")} value={pick.stage} options={STAGES} optionLabel={(o) => t(`stage_${o}`)} onChange={(v) => onPick({ ...pick, stage: (v || "mid") as Stage })} />
      </div>

      {summary && <p className="t-h3 mt-5">{summary}</p>}

      {ir?.paddy ? (
        <div className="mt-4 rounded-md bg-ink/[0.05] px-4 py-3">
          <p className="flex items-start gap-2.5">
            <Info className="mt-1 size-5 shrink-0 text-ink-soft" aria-hidden="true" />
            <span className="min-w-0">{t("awd_tip")}</span>
          </p>
        </div>
      ) : (
        plan.length > 0 && (
          <ol className="mt-4 grid gap-1" style={{ gridTemplateColumns: `repeat(${plan.length}, minmax(0, 1fr))` }}>
            {plan.map((p) => {
              const d = parseDay(p.date);
              const next = p.date === nextDate;
              const label =
                p.action === "irrigate"
                  ? `${numberFmt(lang, p.amount_mm ?? 0)} mm`
                  : p.action === "skip_rain"
                    ? t("plan_skip")
                    : "";
              return (
                <li
                  key={p.date}
                  className={cn("flex min-w-0 flex-col items-center gap-1 rounded-md border-2 px-0.5 py-2 text-center", next ? "border-haldi" : "border-transparent")}
                >
                  <span className="text-[13px] font-medium leading-tight">{d ? wd.format(d.date) : ""}</span>
                  <span className="t-num text-[13px] leading-tight text-ink-soft">{d ? dd.format(d.date) : ""}</span>
                  {p.action === "irrigate" ? (
                    <Droplet className="mt-1 size-6 fill-ink text-ink" aria-hidden="true" />
                  ) : p.action === "skip_rain" ? (
                    <CloudRain className="mt-1 size-6 text-ink-soft" aria-hidden="true" />
                  ) : (
                    <Minus className="mt-1 size-6 text-rule" aria-hidden="true" />
                  )}
                  <span className={cn("t-num min-h-[1.2em] whitespace-nowrap text-[12px] leading-tight", p.action === "irrigate" ? "text-ink" : "text-ink-soft")}>{label}</span>
                  <span className="sr-only">{shortDay(loc, p.date)}</span>
                </li>
              );
            })}
          </ol>
        )
      )}
    </section>
  );
}
