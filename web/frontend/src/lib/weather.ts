// Weather & water: the pick, the answer cache and the text helpers shared by the tab, the slip line and the badge.
import type { DeviceFix, Soil, Stage, TextItem, WeatherAdvice, WxAlert } from "./api";
import { MARKET_CROPS, cap, monthName, numberFmt, parseDay, type T } from "./text";
import { intlLocale } from "./ui";

export const WEATHER_CROPS = [...MARKET_CROPS, "chilli", "pea", "grape"];
export const SOILS: Soil[] = ["sandy", "loam", "clay"];
export const STAGES: Stage[] = ["early", "mid", "late"];

export interface WeatherPick {
  crop: string;
  state: string;
  district: string;
  soil: Soil;
  stage: Stage;
}

/* ── shared helpers (also used by the slip line and the tab badge) ─────── */
export const answers = new Map<string, WeatherAdvice | null>();

export function weatherKey(p: WeatherPick, lang: string, fix: DeviceFix | null): string {
  return p.state && p.district ? [p.crop, p.state, p.district, p.soil, p.stage, lang, fix ? `${fix.lat.toFixed(3)},${fix.lon.toFixed(3)}` : ""].join("|") : "";
}

/** The diagnosis' own advice, while the pickers still describe it (it was asked for with the default soil and stage). */
export function seedFor(p: WeatherPick, seed: WeatherAdvice | null | undefined): WeatherAdvice | null {
  if (!seed || !p.state || !p.district) return null;
  const soil = seed.irrigation?.soil ?? "loam";
  const stage = seed.irrigation?.stage ?? "mid";
  return (seed.location?.district ?? p.district) === p.district && soil === p.soil && stage === p.stage ? seed : null;
}

export const cachedWeather = (key: string) => (key ? answers.get(key) : undefined);
export const hasHigh = (w: WeatherAdvice | null | undefined) => !!w?.available && (w.alerts ?? []).some((a) => a.level === "high");

export const shortDay = (loc: string, iso: string) => {
  const p = parseDay(iso);
  return p ? new Intl.DateTimeFormat(loc, { weekday: "short", day: "numeric", month: "short" }).format(p.date) : iso;
};
export const dateSpan = (loc: string, from: string, to: string) => (from === to ? shortDay(loc, from) : `${shortDay(loc, from)} – ${shortDay(loc, to)}`);

export function threatName(t: T, threat: string): string {
  const k = `threat_${threat}`;
  const s = t(k);
  return s === k ? cap(threat.replace(/_/g, " ")) : s;
}

/** A text item in the farmer's language: ISO dates as short dates, numbers grouped, month numbers as names. "" for an unknown key. */
export function wxText(t: T, item: TextItem | null | undefined, lang: string): string {
  if (!item) return "";
  const loc = intlLocale(lang);
  const vars: Record<string, string> = {};
  for (const [k, v] of Object.entries(item.vars ?? {})) {
    const s = String(v);
    if (/^\d{4}-\d{2}-\d{2}/.test(s)) vars[k] = shortDay(loc, s);
    else if (k === "month") vars[k] = monthName(t, Number(s)) || s;
    else if (s.trim() !== "" && Number.isFinite(Number(s))) vars[k] = numberFmt(lang, Number(s));
    else vars[k] = s;
  }
  const out = t(item.key, vars);
  return out === item.key ? "" : out;
}

const byLevel = (a: WxAlert, b: WxAlert) => (a.level === b.level ? a.from.localeCompare(b.from) : a.level === "high" ? -1 : 1);
export const sortedAlerts = (w: WeatherAdvice | null | undefined) => [...(w?.alerts ?? [])].sort(byLevel);
