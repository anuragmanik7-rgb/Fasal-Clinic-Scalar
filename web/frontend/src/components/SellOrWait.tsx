// "Sell or wait": the verdict, its reasons, price now against the usual, and two years of mandi prices.
// The chart is hand-written SVG: one ink line, the usual range as a 10% ink wash, MSP as a dashed reference,
// today's price as the one haldi mark. Hairline grid, text in text tokens, crosshair + tooltip on hover and keys.
import { Store } from "lucide-react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent, type Ref } from "react";
import type { MarketAdvice } from "@/lib/api";
import { MARKET_CROPS, cap, dayLabel, numberFmt, parseDay, reasonText, verdictText } from "@/lib/text";
import { intlLocale, store, useUi } from "@/lib/ui";
import { useWidth } from "@/lib/useWidth";
import { cn } from "@/lib/utils";
import { SelectField } from "./AdviceForm";
import { Working } from "./marks";

const rupees = (lang: string, v: number) => `₹${numberFmt(lang, v)}`;
const commodityName = (m: MarketAdvice) => (m.commodity ? m.commodity.replace(/\s*\(/g, " (") : cap(m.crop));

/** The "Sell or wait" panel body: which series, the verdict, reasons, prices and the chart. */
export function SellOrWait({ m, lang }: { m: MarketAdvice; lang: string }) {
  const { t } = useUi();
  const loc = intlLocale(lang);
  const where = m.current?.level === "state" ? m.state : m.district || m.state;
  const series = (
    <p className="text-[15px] leading-snug text-ink-soft">
      <span lang="en">{commodityName(m)}</span>
      {where && <span lang="en"> · {where}</span>}
    </p>
  );

  if (m.advice === "no_data" || !m.current) {
    return (
      <div className="min-w-0">
        {series}
        <p className="t-h3 mt-2 text-ink-soft">{t("advice_no_data")}</p>
      </div>
    );
  }

  const reasons = (m.reasons ?? []).map((r) => reasonText(t, r, lang)).filter(Boolean);
  const asOfShort = dayLabel(loc, m.current.as_of || m.data_as_of);
  const noteDate = dayLabel(loc, m.data_as_of || m.current.as_of, true);
  const best = m.best_mandi;

  return (
    <div className="grid min-w-0 grid-cols-1 gap-x-10 gap-y-7 lg:grid-cols-12">
      <div className="min-w-0 lg:col-span-5">
        {series}
        <p className="t-display-s mt-2">{verdictText(t, m, lang)}</p>
        {reasons.length > 0 && (
          <ul className="mt-3 space-y-1.5">
            {reasons.map((s) => (
              <li key={s} className="flex gap-3">
                <span aria-hidden="true" className="mt-[0.8em] h-[1.5px] w-3 shrink-0 bg-ink-soft" />
                <span className="min-w-0">{s}</span>
              </li>
            ))}
          </ul>
        )}

        <dl className="mt-5 grid grid-cols-2 gap-x-4 border-t border-rule pt-4">
          {/* values share a baseline even when one label wraps */}
          <div className="flex min-w-0 flex-col">
            <dt className="text-[15px] leading-snug text-ink-soft">{t("price_now")}</dt>
            <dd className="t-num mt-auto text-[28px] leading-tight">{rupees(lang, m.current.price)}</dd>
          </div>
          {m.usual_now != null && (
            <div className="flex min-w-0 flex-col">
              <dt className="text-[15px] leading-snug text-ink-soft">{t("price_usual")}</dt>
              <dd className="t-num mt-auto text-[28px] leading-tight">{rupees(lang, m.usual_now)}</dd>
            </div>
          )}
        </dl>
        <p className="mt-1 text-[15px] leading-snug text-ink-soft">
          ₹ {t("per_quintal")}
          {where && <span lang="en"> · {where}</span>}
          {asOfShort && <span className="t-num font-normal"> · {asOfShort}</span>}
        </p>

        {best && (
          <p className="mt-4 flex items-start gap-2.5">
            <Store className="mt-0.5 size-5 shrink-0 text-ink-soft" aria-hidden="true" />
            <span className="min-w-0">{t("best_mandi", { district: best.district, price: numberFmt(lang, best.price) })}</span>
          </p>
        )}
      </div>

      <div className="min-w-0 lg:col-span-7">
        <PriceChart m={m} lang={lang} />
        {noteDate && <p className="mt-3 text-[15px] leading-snug text-ink-soft">{t("data_note", { date: noteDate })}</p>}
      </div>
    </div>
  );
}

/* ── The chart ──────────────────────────────────────────────────────── */
interface Pt {
  /** months since year 0; a monthly price sits mid-month (idx + 0.5) */
  x: number;
  v: number;
  band: [number, number] | null;
  /** Date of the point, for labels */
  date: Date;
  now?: boolean;
  /** today's price is a monthly one (as_of "YYYY-MM") */
  monthly?: boolean;
}
interface Model {
  points: Pt[];
  segments: { x: number; v: number }[][];
  /** the usual range, broken where a month has too little data */
  band: { x: number; lo: number; hi: number }[][];
  now: Pt | null;
  x0: number;
  x1: number;
  msp: number | null;
  lo: number;
  hi: number;
  ticks: number[];
}

const ymIdx = (s: string) => {
  const r = /^(\d{4})-(\d{2})/.exec(s);
  return r ? +r[1] * 12 + (+r[2] - 1) : NaN;
};
const mean = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;

function chartModel(m: MarketAdvice): Model | null {
  const hist = (m.history ?? [])
    .map((h) => ({ idx: ymIdx(h.month), v: Number(h.modal) }))
    .filter((h) => Number.isFinite(h.idx) && Number.isFinite(h.v) && h.v > 0)
    .sort((a, b) => a.idx - b.idx);
  if (hist.length < 2) return null;
  const lastIdx = hist[hist.length - 1].idx;
  const pts = hist.filter((h) => h.idx > lastIdx - 24);
  const firstIdx = pts[0].idx;

  // Today's price sits at its own date, never left of the last month.
  let nowX: number | null = null;
  const asOf = parseDay(m.current?.as_of);
  if (m.current?.price && asOf) {
    const d = asOf.date;
    const dim = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate();
    const idx = d.getFullYear() * 12 + d.getMonth();
    nowX = Math.max(asOf.monthly ? idx + 0.5 : idx + (d.getDate() - 0.5) / dim, lastIdx + 0.5);
  }
  const nowIdx = nowX != null ? Math.floor(nowX) : lastIdx;

  // The usual range: each calendar month's p25–p75 share, times the trailing 12-month mean (the year's level),
  // pinned so this month's median equals usual_now. It runs three months past today: the outlook window.
  const byMonth = new Map((m.season_band ?? []).map((b) => [b.month, b]));
  const all = new Map(hist.map((h) => [h.idx, h.v]));
  const firstYear = mean(hist.slice(0, 12).map((h) => h.v));
  const level = (idx: number) => {
    const i = Math.min(idx, lastIdx);
    const w: number[] = [];
    for (let j = i - 11; j <= i; j++) {
      const v = all.get(j);
      if (v != null) w.push(v);
    }
    return w.length >= 6 ? mean(w) : firstYear;
  };
  const bandAt = new Map<number, [number, number]>();
  const band: Model["band"] = [];
  if (byMonth.size) {
    const nb = byMonth.get((nowIdx % 12) + 1);
    const k = nb && m.usual_now ? Math.min(1.25, Math.max(0.8, m.usual_now / (nb.median * level(nowIdx)))) : 1;
    let run: { x: number; lo: number; hi: number }[] = [];
    for (let idx = firstIdx; idx <= nowIdx + 3; idx++) {
      const b = byMonth.get((idx % 12) + 1);
      if (!b) {
        if (run.length) band.push(run);
        run = [];
        continue;
      }
      const L = level(idx) * k;
      run.push({ x: idx + 0.5, lo: b.p25 * L, hi: b.p75 * L });
      bandAt.set(idx, [b.p25 * L, b.p75 * L]);
    }
    if (run.length) band.push(run);
  }

  const dateOf = (idx: number) => new Date(Math.floor(idx / 12), idx % 12, 15, 12);
  const points: Pt[] = pts.map((p) => ({ x: p.idx + 0.5, v: p.v, band: bandAt.get(p.idx) ?? null, date: dateOf(p.idx) }));
  const segments: Model["segments"] = [];
  let seg: { x: number; v: number }[] = [];
  pts.forEach((p, i) => {
    if (i > 0 && p.idx - pts[i - 1].idx > 1) {
      segments.push(seg);
      seg = [];
    }
    seg.push({ x: p.idx + 0.5, v: p.v });
  });
  segments.push(seg);

  let now: Pt | null = null;
  if (nowX != null && m.current) {
    now = { x: nowX, v: m.current.price, band: bandAt.get(nowIdx) ?? null, date: asOf!.date, now: true, monthly: asOf!.monthly };
    if (nowX - (lastIdx + 0.5) > 0.05 && nowIdx - lastIdx <= 1) seg.push({ x: nowX, v: now.v });
    if (nowX - (lastIdx + 0.5) > 0.05) points.push(now);
    else points[points.length - 1] = { ...now, x: lastIdx + 0.5 };
  }

  const values = [...pts.map((p) => p.v), ...(now ? [now.v] : []), ...band.flat().flatMap((b) => [b.lo, b.hi])];
  let min = Math.min(...values);
  let max = Math.max(...values);
  const msp = m.msp && m.msp > min * 0.6 && m.msp < max * 1.6 ? m.msp : null;
  if (msp) {
    min = Math.min(min, msp);
    max = Math.max(max, msp);
  }
  const pad = (max - min) * 0.04 || max * 0.05;
  const { lo, hi, ticks } = niceScale(min - pad, max + pad);
  const bandEnd = band.length ? band[band.length - 1][band[band.length - 1].length - 1].x : 0;
  return { points, segments, band, now, x0: firstIdx + 0.5, x1: Math.max(bandEnd, nowX ?? 0, lastIdx + 0.5), msp, lo, hi, ticks };
}

function niceScale(min: number, max: number) {
  const span = Math.max(max - min, 1);
  const pow = 10 ** Math.floor(Math.log10(span / 4));
  for (const s of [1, 2, 2.5, 5, 10, 20]) {
    const step = s * pow;
    const lo = Math.floor(min / step) * step;
    const hi = Math.ceil(max / step) * step;
    const n = Math.round((hi - lo) / step);
    if (n <= 5) return { lo, hi, ticks: Array.from({ length: n + 1 }, (_, i) => lo + i * step) };
  }
  return { lo: min, hi: max, ticks: [min, max] };
}

export function PriceChart({ m, lang }: { m: MarketAdvice; lang: string }) {
  const { t } = useUi();
  const loc = intlLocale(lang);
  const model = useMemo(() => chartModel(m), [m]);
  const [wrap, measured] = useWidth<HTMLDivElement>();
  // Until the real width is known the chart draws at a nominal width, scaled to fit; then it is exact, 1:1.
  const W = measured || 640;
  const [active, setActive] = useState<number | null>(null);
  // Month labels differ in width by script, so measure them and hide any that would touch a neighbour,
  // keeping the January (year) labels first.
  const axis = useRef<SVGGElement>(null);
  useLayoutEffect(() => {
    const g = axis.current;
    if (!g) return;
    let live = true;
    const fit = () => {
      if (!live) return;
      const els = Array.from(g.querySelectorAll<SVGGElement>("g[data-pri]"));
      els.forEach((el) => el.removeAttribute("visibility"));
      const kept: { l: number; r: number }[] = [];
      const boxes = els.map((el) => {
        const b = el.getBBox();
        return { el, l: b.x - 5, r: b.x + b.width + 5, pri: Number(el.dataset.pri) };
      });
      for (const b of boxes.sort((p, q) => p.pri - q.pri)) {
        if (kept.some((k) => b.l < k.r && b.r > k.l)) b.el.setAttribute("visibility", "hidden");
        else kept.push(b);
      }
    };
    fit();
    void document.fonts?.ready.then(fit);
    return () => {
      live = false;
    };
  });
  const fmt = useMemo(
    () => ({
      short: new Intl.DateTimeFormat(loc, { month: "short" }),
      long: new Intl.DateTimeFormat(loc, { month: "long", year: "numeric" }),
      day: new Intl.DateTimeFormat(loc, { day: "numeric", month: "short" }),
    }),
    [loc],
  );
  if (!model) return null;

  const narrow = W < 520;
  const PH = narrow ? 156 : 196; // plot height
  const T = 8;
  const XB = 38; // x-axis band: month, then year
  const yLabels = model.ticks.map((v) => numberFmt(lang, v));
  const G = Math.ceil(Math.max(...yLabels.map((s) => s.length)) * 7.4) + 12;
  const R = 10;
  const { x0, x1, lo, hi } = model;
  const sx = (x: number) => G + ((x - x0) / (x1 - x0 || 1)) * (W - G - R);
  const sy = (v: number) => T + ((hi - v) / (hi - lo || 1)) * PH;
  const crisp = (y: number) => Math.round(y) + 0.5;

  // Month ticks: every 3 months when there is room, else every 6; the year under January and under the first tick.
  const perMonth = (W - G - R) / (x1 - x0 || 1);
  const every = perMonth >= 19 ? 3 : 6;
  const xTicks: { x: number; month: string; year: string | null }[] = [];
  for (let idx = Math.ceil(x0 - 0.5); idx + 0.5 <= x1 + 1e-6; idx++) {
    const m0 = ((idx % 12) + 12) % 12;
    if (m0 % every !== 0) continue;
    const d = new Date(Math.floor(idx / 12), m0, 15);
    xTicks.push({ x: idx + 0.5, month: fmt.short.format(d), year: m0 === 0 || xTicks.length === 0 ? String(d.getFullYear()) : null });
  }

  const linePath = model.segments
    .filter((s) => s.length)
    .map((s) => s.map((p, i) => `${i ? "L" : "M"}${sx(p.x).toFixed(1)},${sy(p.v).toFixed(1)}`).join(""))
    .join("");
  const bandPath = model.band
    .map(
      (run) =>
        `M${run.map((b) => `${sx(b.x).toFixed(1)},${sy(b.hi).toFixed(1)}`).join("L")}L${[...run]
          .reverse()
          .map((b) => `${sx(b.x).toFixed(1)},${sy(b.lo).toFixed(1)}`)
          .join("L")}Z`,
    )
    .join("");

  const pts = model.points;
  const pointTitle = (p: Pt) => (p.now ? `${t("price_now")} · ${(p.monthly ? fmt.long : fmt.day).format(p.date)}` : fmt.long.format(p.date));
  const bandText = (p: Pt) => (p.band ? `${t("chart_band")}: ${rupees(lang, round10(p.band[0]))}–${numberFmt(lang, round10(p.band[1]))}` : "");
  const readout = (p: Pt) => [`${pointTitle(p)}: ${rupees(lang, p.v)}`, bandText(p)].filter(Boolean).join(", ");
  const a = active != null ? pts[active] : null;

  const pick = (e: PointerEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const px = e.clientX - r.left;
    let best = 0;
    pts.forEach((p, i) => {
      if (Math.abs(sx(p.x) - px) < Math.abs(sx(pts[best].x) - px)) best = i;
    });
    setActive(best);
  };
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const last = pts.length - 1;
    const cur = active ?? last;
    const next =
      e.key === "ArrowLeft" || e.key === "ArrowDown" ? Math.max(0, cur - 1)
      : e.key === "ArrowRight" || e.key === "ArrowUp" ? Math.min(last, cur + 1)
      : e.key === "Home" ? 0
      : e.key === "End" ? last
      : null;
    if (next == null) return;
    e.preventDefault();
    setActive(next);
  };

  const ax = a ? sx(a.x) : 0;
  const side = ax < W * 0.3 ? "left" : ax > W * 0.7 ? "right" : "mid";

  return (
    <figure className="min-w-0">
      <figcaption>
        <span className="flex flex-wrap items-baseline justify-between gap-x-4">
          <span className="t-label">{t("chart_label")}</span>
          <span className="text-[15px] leading-snug text-ink-soft">₹ {t("per_quintal")}</span>
        </span>
        <span className="mt-1 flex flex-wrap items-center gap-x-5 gap-y-1 text-[15px] leading-snug text-ink-soft">
          <span className="inline-flex items-center gap-2">
            <svg viewBox="0 0 14 14" width="14" height="14" aria-hidden="true" className="shrink-0">
              <circle cx="7" cy="7" r="5" className="fill-haldi" />
            </svg>
            {t("price_now")}
          </span>
          {model.band.length > 0 && (
            <span className="inline-flex items-center gap-2">
              <span aria-hidden="true" className="h-3 w-5 shrink-0 rounded-[2px] bg-ink/10" />
              {t("chart_band")}
            </span>
          )}
          {model.msp && (
            <span className="inline-flex items-center gap-2">
              <svg viewBox="0 0 22 4" width="22" height="4" aria-hidden="true" className="shrink-0 overflow-visible">
                <line x1="0" y1="2" x2="22" y2="2" className="stroke-ink-soft" strokeWidth="1.5" strokeDasharray="5 3" />
              </svg>
              <span>
                {t("msp_line")} <span className="t-num font-medium">{rupees(lang, model.msp)}</span>
              </span>
            </span>
          )}
        </span>
      </figcaption>

      <div
        ref={wrap}
        role="slider"
        tabIndex={0}
        aria-label={t("chart_label")}
        aria-valuemin={0}
        aria-valuemax={pts.length - 1}
        aria-valuenow={active ?? pts.length - 1}
        aria-valuetext={readout(a ?? pts[pts.length - 1])}
        className="relative mt-3 cursor-crosshair touch-pan-y rounded-sm outline-offset-4"
        style={{ height: T + PH + XB }}
        onPointerMove={pick}
        onPointerDown={pick}
        onPointerLeave={(e) => e.pointerType === "mouse" && setActive(null)}
        onKeyDown={onKey}
        onFocus={() => setActive((i) => i ?? pts.length - 1)}
        onBlur={() => setActive(null)}
      >
        {(
          <svg width="100%" height={T + PH + XB} viewBox={`0 0 ${W} ${T + PH + XB}`} preserveAspectRatio="xMinYMin meet" aria-hidden="true" className="absolute inset-0 overflow-visible">
            {/* hairline grid and y labels */}
            {model.ticks.map((v, i) => (
              <g key={v}>
                <line x1={G} x2={W - R} y1={crisp(sy(v))} y2={crisp(sy(v))} className={i === 0 ? "stroke-field/70" : "stroke-rule"} strokeWidth="1" />
                <text x={G - 8} y={sy(v) + 4.5} textAnchor="end" className="t-num fill-ink-soft" fontSize="13" fontWeight="500">
                  {yLabels[i]}
                </text>
              </g>
            ))}
            {/* x ticks */}
            <g ref={axis}>
              {xTicks.map((k) => {
                const x = sx(k.x);
                const anchor = x > W - R - 14 ? "end" : "middle";
                return (
                  <g key={k.x}>
                    <line x1={crisp(x)} x2={crisp(x)} y1={T + PH} y2={T + PH + 5} className="stroke-field/70" strokeWidth="1" />
                    <g data-pri={k.year ? 0 : 1}>
                      <text x={x} y={T + PH + 19} textAnchor={anchor} className="fill-ink-soft" fontSize="13" fontWeight="500">
                        {k.month}
                      </text>
                      {k.year && (
                        <text x={x} y={T + PH + 34} textAnchor={anchor} className="t-num fill-ink-soft" fontSize="13" fontWeight="600">
                          {k.year}
                        </text>
                      )}
                    </g>
                  </g>
                );
              })}
            </g>
            {bandPath && <path d={bandPath} className="fill-ink/10" />}
            {model.msp && (
              <line x1={G} x2={W - R} y1={sy(model.msp)} y2={sy(model.msp)} className="stroke-ink-soft" strokeWidth="1.5" strokeDasharray="6 4" />
            )}
            <path d={linePath} fill="none" className="stroke-ink" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
            {a && (
              <g>
                <line x1={crisp(ax)} x2={crisp(ax)} y1={T} y2={T + PH} className="stroke-ink-soft" strokeWidth="1" />
                {!a.now && (
                  <>
                    <circle cx={ax} cy={sy(a.v)} r="6.5" className="fill-card" />
                    <circle cx={ax} cy={sy(a.v)} r="4.5" className="fill-ink" />
                  </>
                )}
              </g>
            )}
            {model.now && (
              <g>
                <circle cx={sx(model.now.x)} cy={sy(model.now.v)} r="7" className="fill-card" />
                <circle cx={sx(model.now.x)} cy={sy(model.now.v)} r="5" className="fill-haldi" />
              </g>
            )}
          </svg>
        )}
        {a && (
          <div
            aria-hidden="true"
            className="pointer-events-none absolute z-10 w-max max-w-[15rem] rounded-md border border-rule bg-card px-3 py-2 shadow-[0_4px_14px_hsl(var(--ink)/0.14)]"
            style={{
              top: -10,
              left: side === "left" ? Math.max(0, ax - 18) : side === "right" ? undefined : ax,
              right: side === "right" ? Math.max(0, W - ax - 18) : undefined,
              transform: side === "mid" ? "translate(-50%, -100%)" : "translateY(-100%)",
            }}
          >
            <p className="t-num text-[19px] leading-tight">{rupees(lang, a.v)}</p>
            <p className="text-[14px] leading-snug text-ink-soft">{pointTitle(a)}</p>
            {a.band && <p className="text-[14px] leading-snug text-ink-soft">{bandText(a)}</p>}
          </div>
        )}
      </div>

      {/* The same numbers as a table, for screen readers. */}
      <table className="sr-only">
        <caption>{t("chart_label")}</caption>
        <tbody>
          {pts.map((p) => (
            <tr key={p.x}>
              <th scope="row">{pointTitle(p)}</th>
              <td>{rupees(lang, p.v)}</td>
              <td>{bandText(p)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}

const round10 = (v: number) => Math.round(v / 10) * 10;

/* ── The "Sell or wait" section: pickers, then the panel ──────────────── */
export interface MarketPick {
  crop: string;
  state: string;
  district: string;
}

// Answers survive tab switches: one per crop, place and offline flag; null when the request failed.
const answers = new Map<string, MarketAdvice | null>();

import { PickPlace } from "@/components/PickPlace";

export function MarketSection(props: {
  pick: MarketPick;
  onPick: (p: MarketPick) => void;
  /** the advice from the last diagnosis, shown as it is while the pickers still match it */
  seed: MarketAdvice | null;
  offline: boolean;
  headingRef: Ref<HTMLHeadingElement>;
}) {
  const { pick, onPick, seed, offline, headingRef } = props;
  const { t, lang, meta, backend } = useUi();
  const { crop, state, district } = pick;
  const fromSeed = seed && seed.crop === crop && (seed.state ?? "") === state && (seed.district ?? "") === district ? seed : null;
  const key = !fromSeed && state && district ? `${crop}|${state}|${district}|${offline}` : "";
  const [, setVersion] = useState(0);
  const [last, setLast] = useState<MarketAdvice | null>(null);
  useEffect(() => {
    if (!key || answers.has(key)) return;
    const ctrl = new AbortController();
    backend
      .market(crop, state, district, { signal: ctrl.signal, offline })
      .then((d) => {
        answers.set(key, d);
        setLast(d);
        setVersion((v) => v + 1);
      })
      .catch(() => {
        if (ctrl.signal.aborted) return;
        answers.set(key, null);
        setVersion((v) => v + 1);
      });
    return () => ctrl.abort();
  }, [backend, key, crop, state, district, offline]);

  const answer = fromSeed ?? (key ? answers.get(key) : undefined); // undefined while it loads
  const loading = !!key && answer === undefined;
  // While the next answer loads, the last one stays, dimmed. A failed request reads as "no recent prices".
  const shown = answer === undefined ? last : (answer ?? { crop, state, district, advice: "no_data" as const });
  const states = Object.keys(meta.states);

  return (
    <section aria-labelledby="sec-market" className="pt-6 lg:pt-10">
      <h1 id="sec-market" ref={headingRef} tabIndex={-1} className="t-display focus-quiet">
        {t("market_title")}
      </h1>
      <div className="mt-6 grid max-w-3xl grid-cols-1 gap-3 sm:grid-cols-3">
        <SelectField
          id="market-crop"
          label={t("crop")}
          value={crop}
          options={[...MARKET_CROPS]}
          optionLabel={cap}
          lang="en"
          onChange={(c) => {
            store("agribloom.crop", c);
            onPick({ ...pick, crop: c });
          }}
        />
        <SelectField id="market-state" label={t("state")} value={state} options={states} onChange={(s) => onPick({ ...pick, state: s, district: meta.states[s]?.[0] ?? "" })} />
        <SelectField id="market-district" label={t("district")} value={district} options={meta.states[state] ?? []} onChange={(d) => onPick({ ...pick, district: d })} />
      </div>

      {!(state && district) && <PickPlace />}
      {state && district && (
        <div className="mt-8 rounded-md border border-rule bg-card px-5 py-6 md:px-8 md:py-7" aria-busy={loading}>
          {shown ? (
            <div className={cn("transition-opacity duration-200", loading && "opacity-60")}>
              <SellOrWait m={shown} lang={lang} />
            </div>
          ) : (
            <p className="flex items-center gap-3 text-ink-soft">
              <Working />
              <span>{t("state_working")}</span>
            </p>
          )}
        </div>
      )}
    </section>
  );
}
