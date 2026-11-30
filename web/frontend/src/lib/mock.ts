// Development-only mock backend: ?mock=1. Loaded with a dynamic import, so it never ships in the main bundle path.
// Canned meta is a snapshot of the real GET /api/meta. Result shapes follow web/API.md and docs/MARKET_AND_LOSS.md.
//   ?outcome=ok|blocked|uncertain|text|invalid|timeout   the diagnosis
//   ?outcome=wait|sell|sell_at_msp|sell_soon|no_data      a confident diagnosis whose "Sell or wait" advice is that one
//                                                         (also forces GET /api/market)
//   ?demo=result-<any outcome above>                      the slip at once, no run
//   ?real=1                                               market and diagnose go to the real server (meta stays canned)
//   ?demo=wx-high|wx-medium|wx-none|wx-dry|wx-skip|wx-paddy|wx-off   the Weather & water tab in that state
//   ?stt=0|1        voice status: server transcription off (the browser's recogniser, else the text box) or on (default)
//   ?mic=off        the mock transcription answers "no_key"; otherwise it returns the next example question
//   ?voice=fail     POST /api/voice fails;  ?voice_audio=tone  replies carry a tone instead of null audio
import type { StageKey } from "@/figure/types";
import {
  httpBackend,
  type Advice,
  type Backend,
  type Helpline,
  type VoiceContext,
  type VoiceReply,
  type VoiceRequest,
  type LossRecord,
  type MarketAdvice,
  type MarketReason,
  type Meta,
  type ResultData,
  type Soil,
  type Stage,
  type StreamEvent,
  type WeatherAdvice,
  type WxAlert,
  type WxPlanDay,
} from "./api";
import metaJson from "./mock-meta.json";
import { detectCrop, isMarketCrop } from "./text";

export const MARKET_OUTCOMES = ["wait", "sell", "sell_at_msp", "sell_soon", "no_data"] as const;
export type MarketOutcome = (typeof MARKET_OUTCOMES)[number];
export type MockOutcome = "ok" | "blocked" | "uncertain" | "text" | "invalid" | "timeout" | MarketOutcome;
const isMarketOutcome = (k: string | null): k is MarketOutcome => !!k && (MARKET_OUTCOMES as readonly string[]).includes(k);

const sleep = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const id = setTimeout(resolve, ms);
    signal?.addEventListener("abort", () => {
      clearTimeout(id);
      reject(new DOMException("aborted", "AbortError"));
    });
  });
const between = (a: number, b: number) => a + Math.random() * (b - a);

const OK_NAMES: Record<string, string> = {
  en: "Tomato Early Blight",
  hi: "टमाटर का अगेती झुलसा",
  hne: "पताल के अगेती झुलसा",
  ta: "தக்காளி இலைக் கருகல் நோய்",
};

const WEATHER = { temp_c: 24.2, rain_mm: 3.4, humidity: 68.0, wind_speed: 10.1, desc: null, source: "open-meteo" };
const DISCLAIMERS = [
  "Validate all recommendations with your local Krishi Vigyan Kendra (KVK).",
  "Wear protective equipment when handling agrochemicals.",
];

/* ── "Sell or wait": 24 months of plausible mandi prices, decided by the rules in MARKET_AND_LOSS.md §2 ── */
interface CropProfile {
  commodity: string;
  /** ₹ per quintal, the 12-month mean today */
  level: number;
  msp: number | null;
  /** Jan…Dec multipliers of the yearly mean */
  shape: number[];
  /** half-width of the usual range, as a share of the median */
  spread: number;
  perishable?: boolean;
}
const PROFILES: Record<string, CropProfile> = {
  rice: { commodity: "Paddy(Dhan)(Common)", level: 2030, msp: 2369, shape: [1.0, 1.01, 1.02, 1.01, 1.0, 1.01, 1.02, 1.03, 1.02, 0.95, 0.96, 0.99], spread: 0.035 },
  maize: { commodity: "Maize", level: 2600, msp: 2225, shape: [1.0, 1.01, 1.02, 1.02, 1.01, 1.02, 1.03, 1.02, 0.98, 0.94, 0.96, 1.01], spread: 0.04 },
  wheat: { commodity: "Wheat", level: 2610, msp: 2425, shape: [1.07, 1.06, 0.98, 0.92, 0.93, 0.95, 0.97, 0.98, 0.99, 1.0, 1.03, 1.05], spread: 0.03 },
  potato: { commodity: "Potato", level: 1130, msp: null, shape: [0.92, 0.88, 0.88, 0.93, 0.98, 1.02, 1.06, 1.09, 1.11, 1.13, 1.08, 0.97], spread: 0.06 },
  tomato: { commodity: "Tomato", level: 1480, msp: null, shape: [0.88, 0.74, 0.76, 0.86, 0.95, 1.1, 1.24, 1.14, 1.04, 1.2, 1.12, 0.97], spread: 0.14, perishable: true },
  onion: { commodity: "Onion", level: 1820, msp: null, shape: [0.98, 0.86, 0.8, 0.83, 0.88, 0.96, 1.06, 1.15, 1.22, 1.26, 1.06, 0.94], spread: 0.12, perishable: true },
  cotton: { commodity: "Cotton", level: 7230, msp: 7121, shape: [1.02, 1.03, 1.04, 1.04, 1.03, 1.02, 1.01, 1.0, 0.99, 0.95, 0.94, 0.98], spread: 0.03 },
  soybean: { commodity: "Soyabean", level: 4620, msp: 5328, shape: [1.02, 1.03, 1.03, 1.02, 1.01, 1.01, 1.02, 1.03, 0.99, 0.94, 0.95, 0.98], spread: 0.035 },
  groundnut: { commodity: "Groundnut", level: 6150, msp: 7263, shape: [1.03, 1.04, 1.05, 1.04, 1.02, 1.01, 1.0, 0.99, 0.98, 0.93, 0.94, 0.99], spread: 0.04 },
};
const SOURCES = [{ name: "CEDA Agri Market Data (Ashoka University), from AGMARKNET", url: "https://agmarknet.ceda.ashoka.edu.in" }];

/** The crop, place and diagnosis each forced advice is shown with. */
const SCENES: Record<MarketOutcome, { crop: string; state: string; district: string; label: string; name: string; cause: "disease" | "pest"; health: number }> = {
  wait: { crop: "maize", state: "Karnataka", district: "Davangere", label: "maize_fall_armyworm", name: "Maize Fall Armyworm", cause: "pest", health: 58 },
  sell: { crop: "potato", state: "Uttar Pradesh", district: "Agra", label: "potato_early_blight", name: "Potato Early Blight", cause: "disease", health: 66 },
  sell_at_msp: { crop: "rice", state: "Chhattisgarh", district: "Raipur", label: "rice_brown_spot", name: "Rice Brown Spot", cause: "disease", health: 61 },
  sell_soon: { crop: "tomato", state: "Karnataka", district: "Tumkur", label: "tomato_early_blight", name: "Tomato Early Blight", cause: "disease", health: 62 },
  no_data: { crop: "chilli", state: "Andhra Pradesh", district: "Guntur", label: "chilli_leaf_curl", name: "Chilli Leaf Curl", cause: "disease", health: 55 },
};
const CENTRES: Record<string, [number, number]> = {
  Raipur: [21.2514, 81.6296], Durg: [21.1904, 81.2849], Davangere: [14.4644, 75.9218], Agra: [27.1767, 78.0081],
  Tumkur: [13.3392, 77.114], Guntur: [16.3067, 80.4365], Rajkot: [22.3039, 70.8022], Bengaluru: [12.9716, 77.5946],
};

/** Deterministic noise in [-1, 1]. */
const wobble = (seed: string, i: number) => {
  let h = 2166136261;
  for (const ch of `${seed}:${i}`) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  return ((h >>> 0) % 2001) / 1000 - 1;
};
const ym = (idx: number) => `${Math.floor(idx / 12)}-${String((idx % 12) + 1).padStart(2, "0")}`;
const iso = (d: Date) => d.toISOString().slice(0, 10);
const round = (v: number, to = 5) => Math.round(v / to) * to;

function noData(crop: string, state: string, district: string): MarketAdvice {
  return { crop, commodity: null, state, district, unit: "quintal", current: null, msp: null, history: [], season_band: [], usual_now: null, outlook: null, advice: "no_data", wait_weeks: null, reasons: [], best_mandi: null, data_as_of: null, sources: SOURCES };
}

export function mockMarket(crop: string, state: string, district: string, forced?: Advice | null): MarketAdvice {
  const p = PROFILES[crop];
  if (!p || forced === "no_data") return noData(crop, state, district);
  const asOf = new Date(Date.now() - 864e5);
  const cm = asOf.getFullYear() * 12 + asOf.getMonth(); // this month, as a month index
  const mean = p.shape.reduce((a, b) => a + b, 0) / 12;
  const median = (m0: number) => p.shape[((m0 % 12) + 12) % 12] / mean; // m0 is 0-based
  const history = Array.from({ length: 24 }, (_, k) => {
    const idx = cm - 23 + k;
    const level = p.level * Math.pow(1.045, (idx - cm) / 12);
    return { month: ym(idx), modal: round(level * median(idx) * (1 + wobble(crop, idx) * p.spread * 0.55)) };
  });
  const season_band = p.shape.map((_, m0) => ({
    month: m0 + 1,
    p25: +(median(m0) * (1 - p.spread)).toFixed(3),
    median: +median(m0).toFixed(3),
    p75: +(median(m0) * (1 + p.spread)).toFixed(3),
  }));
  const yearMean = history.slice(-12).reduce((a, h) => a + h.modal, 0) / 12;
  const usual = round(median(cm) * yearMean, 10);
  const ahead = [1, 2, 3].map((i) => ({ month: ((cm + i) % 12) + 1, pct: (median(cm + i) / median(cm) - 1) * 100 }));
  const rise = ahead.reduce((a, b) => (b.pct > a.pct ? b : a));
  const fall = ahead.reduce((a, b) => (b.pct < a.pct ? b : a));

  // Today's price: near the last month, or pushed so the forced advice is the one the rules pick.
  let price = round(history[23].modal * (1 + wobble(crop, 999) * 0.015));
  if (forced === "wait") price = round(usual * 0.97);
  if (forced === "sell") price = round(usual * (1 + p.spread + 0.06));
  if (forced === "sell_at_msp" && p.msp) price = Math.min(price, round(p.msp * 0.81));
  if (crop === "rice" && forced !== "wait" && forced !== "sell") price = 1917; // the contract's example

  // This month's modal so far sits close to today's price, as it does in the real series.
  history[23] = { ...history[23], modal: round((history[23].modal + 3 * price) / 4) };
  const msp = p.msp;
  let advice: Advice;
  if (msp && price < msp) advice = "sell_at_msp";
  else if (p.perishable) advice = "sell_soon";
  else if (rise.pct >= 6 && price <= usual) advice = "wait";
  else if (price >= usual * (1 + p.spread) || fall.pct < -2) advice = "sell";
  else advice = "sell";
  if (forced && forced !== advice && !(forced === "sell_at_msp" && !msp)) advice = forced;

  const vsUsual = (price / usual - 1) * 100;
  const pct = (v: number) => String(Math.round(Math.abs(v)));
  const reasons: MarketReason[] = [];
  const nowMonth = String((cm % 12) + 1);
  if (advice === "sell_at_msp") reasons.push({ key: "reason_below_msp", vars: { msp: String(msp) } });
  if (advice === "wait") reasons.push({ key: "reason_rise_ahead", vars: { pct: pct(rise.pct), month: String(rise.month) } });
  if (Math.abs(vsUsual) >= 3) reasons.push({ key: vsUsual > 0 ? "reason_above_usual" : "reason_below_usual", vars: { pct: pct(vsUsual), month: nowMonth } });
  if ((advice === "sell" || advice === "sell_soon") && fall.pct < -2) reasons.push({ key: "reason_fall_ahead", vars: { pct: pct(fall.pct), month: String(fall.month) } });
  if (advice === "sell_at_msp" && rise.pct >= 4) reasons.push({ key: "reason_rise_ahead", vars: { pct: pct(rise.pct), month: String(rise.month) } });

  let wait_weeks: number | null = null;
  if (advice === "wait") {
    const to = new Date(asOf.getFullYear(), asOf.getMonth() + (rise.month - 1 - asOf.getMonth() + 12) % 12, 15);
    wait_weeks = Math.max(1, Math.round((to.getTime() - asOf.getTime()) / (7 * 864e5)));
  }
  const districts = (metaJson as unknown as Meta).states[state] ?? [];
  const other = districts.find((d) => d !== district);
  const better = round(price * 1.045);
  const best_mandi = other && advice !== "sell_soon" && advice !== "sell" ? { district: crop === "rice" && district === "Raipur" ? "Durg" : other, price: crop === "rice" && price === 1917 ? 1960 : better } : null;

  return {
    crop, commodity: p.commodity, state, district, unit: "quintal",
    current: { price, as_of: iso(asOf), level: "district", source: "ceda" },
    msp, history, season_band, usual_now: usual,
    outlook: { best_month: rise.month, typical_change_pct: +rise.pct.toFixed(1) },
    advice, wait_weeks, reasons, best_mandi, data_as_of: iso(asOf), sources: SOURCES,
  };
}

/* ── The crop-loss record (MARKET_AND_LOSS.md §3) ─────────────────────── */
function mockLoss(o: {
  key: string; crop: string; state: string; district: string; cause: "disease" | "pest" | "unknown"; name: string | null;
  confidence: number; healthBefore: number | null; source: "photo" | "device" | "district"; hoursAgo: number; noExif?: boolean;
}): LossRecord {
  const now = new Date();
  const taken = o.noExif ? now : new Date(now.getTime() - o.hoursAgo * 36e5);
  const [clat, clon] = CENTRES[o.district] ?? CENTRES.Raipur;
  const off = o.source === "district" ? [0, 0] : [wobble(o.key, 1) * 0.04, wobble(o.key, 2) * 0.04];
  const hex = (Math.abs(Math.imul(o.key.length * 2654435761, 97 + o.key.charCodeAt(0))) >>> 0).toString(16).toUpperCase().padStart(6, "0").slice(0, 6);
  const id = `FC-${iso(now).replace(/-/g, "")}-${hex}`;
  const m = now.getMonth() + 1;
  const season = m >= 6 && m <= 10 ? "kharif" : m >= 4 && m <= 5 ? "zaid" : "rabi";
  const dmg = o.healthBefore == null ? null : 100 - o.healthBefore;
  return {
    record_id: id,
    created_at: now.toISOString(),
    location: { lat: +(clat + off[0]).toFixed(5), lon: +(clon + off[1]).toFixed(5), source: o.source, accuracy_m: o.source === "device" ? 18 : o.source === "photo" ? 9 : null },
    state: o.state,
    district: o.district,
    crop: o.crop,
    season,
    cause: { type: o.cause, name: o.name },
    damage_pct: dmg == null ? null : { low: Math.max(0, dmg - 7), high: Math.min(100, dmg + 7) },
    ai_confidence: o.confidence,
    photo: { sha256: "9f2c4e1ab7d05e3c8a61f0b2d4c7e98153a6b0c2d1e4f5a6b7c8d9e0f1a2b3c4", taken_at: o.noExif ? null : taken.toISOString(), width: 1280, height: 960 },
    report_by: new Date(taken.getTime() + 72 * 36e5).toISOString(),
    helpline: "14447",
    evidence_pdf_url: `/files/claim_${id}.pdf`,
    cropic_json_url: `/files/claim_${id}.json`,
  };
}

/* ── Weather & water (WEATHER_AND_WATER.md §2–5): seven states of one week ── */
export const WX_VARIANTS = ["high", "medium", "none", "dry", "skip", "paddy", "off"] as const;
export type WxVariant = (typeof WX_VARIANTS)[number];
const isWxVariant = (v: string | null | undefined): v is WxVariant => !!v && (WX_VARIANTS as readonly string[]).includes(v);
/** The crop each demo state is shown with. */
export const WX_DEMO_CROP: Record<WxVariant, string> = { high: "rice", medium: "tomato", none: "wheat", dry: "cotton", skip: "potato", paddy: "rice", off: "rice" };
const WX_NATURAL: Record<string, WxVariant> = { rice: "high", tomato: "medium", maize: "medium", wheat: "none", cotton: "dry", potato: "skip", chilli: "dry" };
// The crop's own weather threat, then the heavy-rain warning that applies to every crop.
const CROP_THREAT: Record<string, { threat: string; type: "disease" | "pest"; why: string }> = {
  rice: { threat: "blast", type: "disease", why: "why_humid_nights" },
  ragi: { threat: "blast", type: "disease", why: "why_humid_nights" },
  tomato: { threat: "early_blight", type: "disease", why: "why_humid_days" },
  potato: { threat: "late_blight", type: "disease", why: "why_humid_nights" },
  wheat: { threat: "yellow_rust", type: "disease", why: "why_humid_days" },
  maize: { threat: "armyworm", type: "pest", why: "why_hot_dry" },
  cotton: { threat: "bollworm", type: "pest", why: "why_humid_days" },
  chilli: { threat: "whitefly", type: "pest", why: "why_hot_dry" },
};
const WEEK: Record<Exclude<WxVariant, "off">, { rain: number[]; chance: number[]; tmax: number[]; tmin: number[]; past: [number, number] }> = {
  high: { rain: [0, 6, 18, 72, 24, 3, 0], chance: [20, 55, 80, 95, 85, 40, 15], tmax: [31, 30, 29, 27, 28, 30, 31], tmin: [23, 24, 24, 23, 23, 23, 22], past: [186, 142] },
  medium: { rain: [0, 0, 2, 0, 1, 0, 0], chance: [10, 15, 35, 20, 25, 10, 10], tmax: [29, 30, 29, 28, 29, 30, 30], tmin: [18, 18, 19, 18, 18, 18, 18], past: [38, 44] },
  none: { rain: [0, 0, 0, 0, 0, 0, 0], chance: [5, 5, 10, 5, 5, 10, 5], tmax: [27, 27, 28, 28, 27, 26, 27], tmin: [14, 14, 15, 15, 14, 13, 14], past: [8, 9] },
  dry: { rain: [0, 0, 0, 0, 0, 0, 0], chance: [5, 5, 5, 5, 10, 5, 5], tmax: [34, 35, 35, 36, 35, 34, 34], tmin: [21, 22, 22, 22, 21, 21, 21], past: [21, 96] },
  skip: { rain: [0, 14, 22, 4, 0, 0, 0], chance: [20, 75, 85, 50, 20, 10, 10], tmax: [30, 28, 27, 28, 29, 30, 30], tmin: [19, 20, 20, 19, 19, 19, 18], past: [64, 70] },
  paddy: { rain: [2, 0, 5, 12, 3, 0, 0], chance: [30, 15, 45, 65, 40, 15, 10], tmax: [30, 31, 30, 29, 29, 30, 31], tmin: [22, 22, 23, 22, 22, 22, 21], past: [132, 150] },
};
const RAW_MM: Record<Soil, number> = { sandy: 25, loam: 45, clay: 60 };
const KC: Record<Stage, number> = { early: 0.6, mid: 1.1, late: 0.8 };

export function mockWeather(variant: WxVariant, crop: string, _state: string, district: string, soil: Soil = "loam", stage: Stage = "mid"): WeatherAdvice {
  const sources = [{ name: "Open-Meteo", url: "https://open-meteo.com" }];
  if (variant === "off") return { available: false, as_of: null, location: { district }, days: [], alerts: [], rain: null, irrigation: null, sources };
  const w = WEEK[variant];
  const now = new Date();
  const dayIso = (i: number) => iso(new Date(now.getFullYear(), now.getMonth(), now.getDate() + i, 12));
  const days = w.rain.map((mm, i) => ({ date: dayIso(i), rain_mm: mm, rain_chance: w.chance[i], tmax: w.tmax[i], tmin: w.tmin[i] }));

  const alerts: WxAlert[] = [];
  const own = CROP_THREAT[crop] ?? { threat: "heat", type: "disease" as const, why: "why_hot_dry" };
  const ownAlert = (level: "high" | "medium", from: number, to: number): WxAlert => ({
    id: `${crop}-${own.threat}-${from}`, crop, threat: own.threat, type: own.type, level, from: dayIso(from), to: dayIso(to),
    reasons: [{ key: own.why, vars: { days: String(to - from + 1), from: dayIso(from), to: dayIso(to) } }],
    action: { key: `act_${own.threat}`, vars: { date: dayIso(from) } },
  });
  if (variant === "high") {
    alerts.push(ownAlert("high", 2, 5));
    alerts.push({ id: `${crop}-heavy_rain-3`, crop, threat: "heavy_rain", type: "weather", level: "medium", from: dayIso(3), to: dayIso(3),
      reasons: [{ key: "why_heavy_rain", vars: { mm: "72", date: dayIso(3) } }], action: { key: "act_heavy_rain", vars: { date: dayIso(5) } } });
  }
  if (variant === "medium") alerts.push(ownAlert("medium", 1, 4));
  if (variant === "paddy") alerts.push({ ...ownAlert("medium", 2, 4), threat: "brown_spot", id: "rice-brown_spot-2", action: { key: "act_brown_spot", vars: {} },
    reasons: [{ key: "why_humid_days", vars: { days: "3", from: dayIso(2), to: dayIso(4) } }] });

  const [past30, normal30] = w.past;
  const departure = Math.round((past30 / normal30 - 1) * 100);
  const category = departure >= 60 ? "large_excess" : departure >= 20 ? "excess" : departure > -20 ? "normal" : departure > -60 ? "deficient" : "large_deficient";
  const dry = variant === "dry";

  // FAO-56 in miniature: ETc = Kc × ET0, effective rain 0.8 × rain, water when the deficit passes RAW,
  // unless 10 mm or more with a 60% chance comes within two days.
  const paddy = crop === "rice";
  const raw = RAW_MM[soil];
  const etc = KC[stage] * (variant === "dry" ? 6.2 : variant === "none" ? 2.6 : 4.4);
  let deficit = variant === "skip" || variant === "dry" ? raw - 3 : variant === "none" ? 2 : raw / 2;
  const plan: WxPlanDay[] = days.map((d, i) => {
    deficit = Math.max(0, deficit + etc - 0.8 * d.rain_mm);
    if (paddy || deficit <= raw) return { date: d.date, action: "none", amount_mm: null, reason_key: "plan_enough" };
    const rainSoon = days.slice(i, i + 3).some((x) => x.rain_mm >= 10 && (x.rain_chance ?? 0) >= 60);
    if (rainSoon) return { date: d.date, action: "skip_rain", amount_mm: null, reason_key: "plan_rain_soon" };
    const mm = Math.round(deficit);
    deficit = 0;
    return { date: d.date, action: "irrigate", amount_mm: mm, reason_key: "plan_dry" };
  });
  const first = plan.find((p) => p.action !== "none");
  const nextWater = plan.find((p) => p.action === "irrigate");
  const rainDay = days.find((d) => d.rain_mm >= 10 && (d.rain_chance ?? 0) >= 60);
  const summary: MarketReason = paddy
    ? { key: "paddy_water", vars: {} }
    : first?.action === "skip_rain" && rainDay
      ? { key: "skip_rain", vars: { day: rainDay.date } }
      : nextWater
        ? { key: "irrigate_on", vars: { day: nextWater.date, mm: String(nextWater.amount_mm), litres: String((nextWater.amount_mm ?? 0) * 4047) } }
        : { key: "no_water_needed", vars: {} };

  const [clat, clon] = CENTRES[district] ?? CENTRES.Raipur;
  return {
    available: true,
    as_of: new Date(now.getTime() - 47 * 60_000).toISOString(),
    location: { district, lat: clat, lon: clon },
    days,
    alerts,
    rain: {
      past30_mm: past30, normal30_mm: normal30, departure_pct: departure, category, dry_spell: dry,
      advice: dry ? [{ key: "dry_mulch" }, { key: "dry_protect" }, { key: "dry_delay_sowing" }, { key: "dry_varieties" }] : [],
    },
    irrigation: {
      soil, stage, paddy,
      plan: paddy ? [] : plan,
      next: !paddy && nextWater ? { date: nextWater.date, amount_mm: nextWater.amount_mm ?? 0, litres_per_acre: (nextWater.amount_mm ?? 0) * 4047 } : null,
      summary,
    },
    sources,
  };
}

const WX_FOR_OUTCOME: Partial<Record<MockOutcome, WxVariant>> = {
  ok: "medium", blocked: "dry", uncertain: "none", text: "skip", sell_at_msp: "high", wait: "medium", sell: "skip", sell_soon: "medium", no_data: "dry",
};

export function mockResult(kind: MockOutcome, lang: string, place?: { state: string; district: string }): ResultData {
  const r = mockResultBase(kind, lang, place);
  const v = WX_FOR_OUTCOME[kind];
  if (!v || !r.crop) return { ...r, weather_advice: null };
  const where = r.market_advice?.state && r.market_advice.district ? { state: r.market_advice.state, district: r.market_advice.district } : place?.state ? place : { state: "Chhattisgarh", district: "Raipur" };
  return { ...r, weather_advice: mockWeather(v, r.crop, where.state, where.district) };
}

function mockResultBase(kind: MockOutcome, lang: string, place?: { state: string; district: string }): ResultData {
  const base = {
    status: "output_complete",
    lang,
    elapsed: 9.4,
    weather: WEATHER,
    final_response: null,
    audio_url: toneUrl(),
    pdf_url: "/files/audit_mock.pdf",
  };
  const at = (fallbackState: string, fallbackDistrict: string) =>
    place?.state && place.district ? place : { state: fallbackState, district: fallbackDistrict };
  if (isMarketOutcome(kind)) {
    const s = SCENES[kind];
    const where = at(s.state, s.district);
    const conf = kind === "wait" ? 0.88 : kind === "no_data" ? 0.79 : 0.9;
    return {
      ...base,
      has_image: true,
      diagnosis: { label: s.label, name: s.name, confidence: conf, source: "efficientnet_b4_cpu", uncertain: false, invalid_image: false, top3: [] },
      crop: s.crop,
      severity: "medium",
      yield_loss: "15-25%",
      treatment:
        s.cause === "pest"
          ? "1. Look inside the whorl for larvae and frass, and crush egg masses by hand.\n2. Spray Emamectin benzoate 5% SG at 0.4 g per litre of water into the whorl.\n- Set up 5 pheromone traps per acre."
          : "1. Remove badly spotted leaves and keep them out of the field.\n2. Spray Mancozeb 75% WP at 2.5 g per litre of water.\n• Repeat after 10 days if new spots appear.",
      recommendations: ["Rain expected: Delay fungicide spray. Ensure field drainage."],
      compliance: { allowed: true, risk_level: "low", violations: [], disclaimers: DISCLAIMERS, alternatives: [] },
      market: null,
      market_advice: mockMarket(s.crop, where.state, where.district, kind),
      loss_record: mockLoss({
        key: kind, crop: s.crop, ...where, cause: s.cause, name: s.name, confidence: conf, healthBefore: s.health,
        source: kind === "wait" || kind === "sell_soon" ? "device" : kind === "no_data" ? "district" : "photo",
        hoursAgo: kind === "sell" ? 61.2 : kind === "no_data" ? 80 : 9.3,
      }),
      health: { before: s.health, after: 84 },
    };
  }
  const tomato = at("Karnataka", "Tumkur");
  switch (kind) {
    case "blocked":
      return {
        ...base,
        has_image: true,
        diagnosis: { label: "cotton_bollworm", name: "Cotton Bollworm", confidence: 0.84, source: "vit", uncertain: false, invalid_image: false, top3: [] },
        crop: "cotton",
        severity: "high",
        yield_loss: "20-35%",
        treatment:
          "1. Set up pheromone traps, 5 per acre, to catch the moths.\n2. Pick and destroy damaged bolls and fallen flowers every week.\n3. Release Trichogramma egg parasitoids if your KVK has them.",
        recommendations: ["Spray only in the evening, when bees are not active."],
        compliance: {
          allowed: false,
          risk_level: "high",
          violations: [{ name: "Endosulfan", status: "BANNED", reason: "Banned since 2011 (Supreme Court order)" }],
          disclaimers: DISCLAIMERS,
          alternatives: [{ for: "Endosulfan", name: "Neem oil 5% spray", type: "botanical", dosage: "5 ml per litre of water", source: "ICAR-NBAIR" }],
        },
        market: { crop: "cotton", modal_price: 7020, msp: 7121, mandi: "Rajkot", distance_km: 42.5, trend: "down" },
        market_advice: mockMarket("cotton", at("Gujarat", "Rajkot").state, at("Gujarat", "Rajkot").district),
        loss_record: mockLoss({ key: "blocked", crop: "cotton", ...at("Gujarat", "Rajkot"), cause: "pest", name: "Cotton Bollworm", confidence: 0.84, healthBefore: 48, source: "device", hoursAgo: 4.6 }),
        health: { before: 48, after: 77 },
      };
    case "uncertain":
      return {
        ...base,
        has_image: true,
        diagnosis: { label: "uncertain_detection", name: "Uncertain - Need clearer photo", confidence: 0.1133, source: "vit", uncertain: true, invalid_image: false, top3: [] },
        crop: "tomato",
        severity: null,
        yield_loss: null,
        treatment: "Consult your nearest Krishi Vigyan Kendra (KVK) for expert advice. Helpline: 1800-180-1551",
        recommendations: ["Rain expected: Delay fungicide spray. Ensure field drainage."],
        compliance: { allowed: true, risk_level: "low", violations: [], disclaimers: DISCLAIMERS, alternatives: [] },
        market: null,
        market_advice: mockMarket("tomato", tomato.state, tomato.district),
        loss_record: mockLoss({ key: "uncertain", crop: "tomato", ...tomato, cause: "unknown", name: null, confidence: 0.1133, healthBefore: null, source: "district", hoursAgo: 0, noExif: true }),
        health: { before: 50, after: 54 },
      };
    case "invalid":
      return {
        ...base,
        has_image: true,
        diagnosis: { label: "invalid_image", name: "Invalid Image", confidence: 0, source: "image_validator", uncertain: false, invalid_image: true, top3: [] },
        crop: null,
        severity: null,
        yield_loss: null,
        treatment: "This doesn't appear to be a crop leaf. Please upload a clear photo of the affected leaf.",
        recommendations: [],
        compliance: { allowed: true, risk_level: "low", violations: [], disclaimers: DISCLAIMERS, alternatives: [] },
        market: null,
        market_advice: null,
        loss_record: null,
        health: null,
        audio_url: null,
      };
    case "text":
      return {
        ...base,
        has_image: false,
        diagnosis: { label: "unknown", name: "Unknown - upload crop photo", confidence: 0, source: null, uncertain: true, invalid_image: false, top3: [] },
        crop: "tomato",
        severity: null,
        yield_loss: null,
        treatment: null,
        recommendations: ["Rain expected: Delay fungicide spray. Ensure field drainage."],
        compliance: { allowed: true, risk_level: "low", violations: [], disclaimers: DISCLAIMERS, alternatives: [] },
        market: null,
        market_advice: mockMarket("tomato", tomato.state, tomato.district),
        loss_record: null,
        health: { before: 50, after: 50 },
      };
    default:
      return {
        ...base,
        has_image: true,
        diagnosis: { label: "tomato_early_blight", name: OK_NAMES[lang] ?? OK_NAMES.en, confidence: 0.91, source: "efficientnet_b4_cpu", uncertain: false, invalid_image: false, top3: [] },
        crop: "tomato",
        severity: "high",
        yield_loss: "30-50%",
        treatment:
          "1. Remove the lower leaves that have spots and burn or bury them away from the field.\n2. Spray Mancozeb 75% WP at 2.5 g per litre of water, covering both sides of the leaves.\n• Repeat after 10 days if new spots appear.\n- Water at the base of the plant in the morning, not on the leaves.",
        recommendations: ["Rain expected: Delay fungicide spray. Ensure field drainage."],
        compliance: { allowed: true, risk_level: "low", violations: [], disclaimers: DISCLAIMERS, alternatives: [] },
        market: { crop: "tomato", modal_price: 1650, msp: null, mandi: "Kolar", distance_km: 61.3, trend: "up" },
        market_advice: mockMarket("tomato", tomato.state, tomato.district),
        loss_record: mockLoss({ key: "ok", crop: "tomato", ...tomato, cause: "disease", name: OK_NAMES[lang] ?? OK_NAMES.en, confidence: 0.91, healthBefore: 62, source: "photo", hoursAgo: 9.3 }),
        health: { before: 62, after: 86 },
      };
  }
}

/** Stage `data` for each outcome, as the real stream sends it. */
export function mockStageData(kind: MockOutcome, lang: string): Partial<Record<StageKey, Record<string, unknown>>> {
  const r = mockResult(kind, lang);
  const d = r.diagnosis!;
  const m = r.market_advice;
  const market = m ? { advice: m.advice, price: m.current?.price ?? null, change_pct: m.outlook?.typical_change_pct ?? null } : null;
  const wa = r.weather_advice?.alerts ?? [];
  const alerts = { high: wa.filter((a) => a.level === "high").length, medium: wa.filter((a) => a.level === "medium").length };
  return {
    orchestrator: { route: kind === "text" ? "knowledge_first" : "vision_first", lang, intent: "disease", crop: r.crop },
    ...(kind === "text"
      ? {}
      : { vision: { label: d.label, name: d.name, confidence: d.confidence, source: d.source, uncertain: d.uncertain, invalid_image: d.invalid_image } }),
    knowledge: { temp_c: WEATHER.temp_c, rain_mm: WEATHER.rain_mm, alerts, ...(market ? { market } : {}) },
    compliance: { allowed: kind !== "blocked", violations: kind === "blocked" ? 1 : 0, risk_level: kind === "blocked" ? "high" : "low" },
    output: {},
  };
}

let cycle = 0;
const IMAGE_CYCLE: MockOutcome[] = ["ok", "blocked", "uncertain"];

export function createMockBackend(params: URLSearchParams): Backend {
  const forced = params.get("outcome") as MockOutcome | null;
  return {
    async meta() {
      await sleep(150);
      return metaJson as unknown as Meta;
    },
    async helpline(state, district) {
      await sleep(250);
      return mockHelpline(state, district);
    },
    async locate(lat) {
      await sleep(900);
      return lat != null ? { state: "Chhattisgarh", district: "Raipur", source: "gps" } : { state: "Karnataka", district: "Mysuru", source: "ip" };
    },
    async transcribe(_audio, _name, lang) {
      await sleep(1200);
      if (params.get("mic") === "off") return { error: "no_key" };
      const said = SAID[lang] ?? SAID.en;
      return { text: said[heard++ % said.length] };
    },
    async followup(question) {
      await sleep(1400);
      if (params.get("followup") === "off") return { answer: null, available: false };
      return {
        answer: `About "${question.slice(0, 60)}": wait for two dry days after rain before you spray, and spray in the evening.`,
        available: true,
      };
    },
    async market(crop, state, district, opts) {
      if (params.get("real") === "1") return httpBackend.market(crop, state, district, opts);
      await sleep(between(350, 700), opts?.signal);
      if (params.get("market") === "fail") throw new Error("HTTP 503");
      const scene = isMarketOutcome(forced) ? SCENES[forced] : null;
      return mockMarket(scene && !PROFILES[crop] ? scene.crop : crop, state, district, isMarketOutcome(forced) ? forced : null);
    },
    async weatherAdvice(q, signal) {
      if (params.get("real") === "1") return httpBackend.weatherAdvice(q, signal);
      await sleep(between(400, 800), signal);
      if (params.get("weather") === "fail") throw new Error("HTTP 503");
      const demo = params.get("demo") ?? "";
      const forced = demo.startsWith("wx-") ? demo.slice(3) : params.get("weather");
      const v: WxVariant = isWxVariant(forced) ? forced : (WX_NATURAL[q.crop] ?? "none");
      return mockWeather(v, v === "paddy" ? "rice" : q.crop, q.state, q.district, q.soil, q.stage);
    },
    async diagnose(form, onEvent, signal) {
      if (params.get("real") === "1") return httpBackend.diagnose(form, onEvent, signal);
      const hasImage = form.get("image") instanceof Blob && (form.get("image") as Blob).size > 0;
      const lang = String(form.get("lang") || "en");
      const place = { state: String(form.get("state") || ""), district: String(form.get("district") || "") };
      const kind: MockOutcome = forced ?? (hasImage ? IMAGE_CYCLE[cycle++ % IMAGE_CYCLE.length] : "text");
      const data = mockStageData(kind, lang);
      const t0 = performance.now();
      const t = () => Math.round((performance.now() - t0) / 10) / 100;
      const send = (ev: StreamEvent) => !signal.aborted && onEvent(ev);
      try {
        send({ type: "start", stages: ["orchestrator", "vision", "knowledge", "compliance", "output"], has_image: kind !== "text" });
        await sleep(between(1000, 1800), signal);
        send({ type: "stage", stage: "orchestrator", state: "done", t: t(), data: data.orchestrator });
        if (kind === "text") send({ type: "stage", stage: "vision", state: "skipped", t: t() });
        else {
          await sleep(between(2500, 4000), signal);
          send({ type: "stage", stage: "vision", state: "done", t: t(), data: data.vision });
        }
        if (kind === "timeout") {
          await sleep(2500, signal);
          send({ type: "error", code: "timeout", message: "The pipeline took longer than 180 s" });
          return;
        }
        await sleep(between(1500, 3500), signal);
        send({ type: "stage", stage: "knowledge", state: "done", t: t(), data: data.knowledge });
        await sleep(between(1000, 2000), signal);
        send({ type: "stage", stage: "compliance", state: "done", t: t(), data: data.compliance });
        await sleep(between(1500, 3000), signal);
        send({ type: "stage", stage: "output", state: "done", t: t(), data: {} });
        await sleep(120, signal);
        send({ type: "result", data: mockResult(kind, lang, place) });
      } catch {
        /* aborted */
      }
    },
    async voiceStatus() {
      await sleep(120);
      return { stt: params.get("stt") !== "0", llm: false, tts: true, stt_model: "mock", llm_model: null };
    },
    async voice(body, signal) {
      if (params.get("real") === "1") return httpBackend.voice(body, signal);
      await sleep(between(700, 1300), signal);
      if (params.get("voice") === "fail") throw new Error("HTTP 503");
      return mockVoice(body, params.get("voice_audio") === "tone" ? toneUrl() : null);
    },
  };
}

/* ── Voice: keyword intents and template replies, standing in for POST /api/voice ── */
const SAID: Record<string, string[]> = {
  en: ["Should I sell my paddy now or wait?", "Will it rain tomorrow?", "My tomato leaves have brown spots with yellow rings"],
  hi: ["धान अभी बेचूं या रुकूं?", "कल बारिश होगी क्या?", "मेरे टमाटर के पत्तों पर भूरे दाग हैं"],
  hne: ["धान ल अभी बेचंव धन रुकंव?", "काली पानी गिरही का?", "पताल के पाना म भूरा दाग हे"],
  mr: ["भात आता विकू की थांबू?", "उद्या पाऊस पडेल का?", "टोमॅटोच्या पानांवर तपकिरी डाग आहेत"],
};
let heard = 0;

function mockHelpline(state: string, district: string): Helpline {
  return {
    national: [
      { key: "kisan_call_center", number: "1800-180-1551", desc: "Kisan Call Center (Free, 24x7)" },
      { key: "crop_insurance", number: "1800-200-7710", desc: "PM Fasal Bima Yojana" },
      { key: "pm_kisan", number: "155261", desc: "PM-KISAN Support" },
      { key: "water_helpline", number: "1800-180-2042", desc: "Water Resource Helpline" },
    ],
    kvk: state
      ? { name: `KVK ${district || state}`, district: district || state, phone: state === "Chhattisgarh" ? null : "0821-2591267" }
      : null,
  };
}

const INTENT_WORDS: [VoiceReply["intent"], RegExp][] = [
  ["photo", /photo|फोटो|फ़ोटो|ছবি|ଫଟୋ|ਫੋਟੋ|ફોટો|ಫೋಟೋ|ఫోటో|புகைப்பட/i],
  ["market", /sell|price|mandi|rate|बेच|भाव|मंडी|दाम|विक|बाजार|বেচ|দর|ବିକ|ਵੇਚ|વેચ|ಮಾರ|అమ్మ|விற்க/i],
  ["water", /water|irrigat|सिंचाई|पानी कब|पानी दू|पानी दे|पाणी|জল দে|ପାଣି|ਪਾਣੀ|પાણી|ನೀರು|నీళ్ళు|தண்ணீர்/i],
  ["weather", /rain|weather|forecast|बारिश|मौसम|बरसात|पानी गिर|पाऊस|বৃষ্টি|ବର୍ଷା|ਮੀਂਹ|વરસાદ|ಮಳೆ|వర్షం|மழை/i],
  ["helpline", /help|call|phone|helpline|kvk|मदद|फोन|मदत|সাহায্য|ସାହାଯ୍ୟ|ਮਦਦ|મદદ|ಸಹಾಯ|సహాయం|உதவி/i],
  ["loss", /loss|insurance|claim|नुकसान|बीमा|विमा|ক্ষতি|ବୀମା|ਬੀਮਾ|વીમા|ವಿಮೆ|బీమా|காப்பீடு/i],
  ["diagnose", /spot|yellow|pest|disease|insect|wilt|leaf|leaves|दाग|पीले|पीला|कीड़|रोग|पत्त|पाना|पिंवरा|पिवळ|डाग|পাতা|ପତ୍ର|ਪੱਤੇ|પાંદ|ಎಲೆ|ఆకు|இலை/i],
];

const REPLY: Record<"en" | "hi", Record<string, string>> = {
  en: {
    need_crop: "Which crop? Tell me the crop name.",
    need_place: "Which district is your farm in? Choose it below or say it.",
    photo: "Please take a clear photo of one sick leaf in daylight. I will check it.",
    market: "{crop} in {district}: {verdict}. The price today is about ₹{price} a quintal.",
    weather: "For {crop} in {district}: about {rain} mm of rain is expected this week. {risk}",
    water: "For {crop} in {district}: {water}",
    diagnose: "This looks like {name}. {step}",
    helpline: "You can call the Kisan Call Center on 1800-180-1551, free, any time.",
    loss: "For crop insurance, take a photo of the damage within 72 hours. Open Crop loss to make the record.",
    chat: "Answers to general questions need the AI key on the server. You can still ask about prices, rain, water or a sick crop.",
    unclear: "Sorry, I did not understand. You can ask, for example: will it rain tomorrow?",
    risk_none: "No weather risk for your crop.",
    risk_some: "Watch for {threat}.",
    wait: "wait, the price usually rises",
    sell: "you can sell now",
    no_water: "No watering needed this week.",
  },
  hi: {
    need_crop: "कौन सी फसल? फसल का नाम बताइए।",
    need_place: "आपका खेत किस जिले में है? नीचे चुनिए या बोलकर बताइए।",
    photo: "बीमार पत्ती की साफ फोटो दिन की रोशनी में खींचिए। मैं उसे जांचूंगा।",
    market: "{district} में {crop}: {verdict}। आज का भाव लगभग ₹{price} प्रति क्विंटल है।",
    weather: "{district} में {crop} के लिए: इस हफ्ते लगभग {rain} मिमी बारिश की उम्मीद है। {risk}",
    water: "{district} में {crop} के लिए: {water}",
    diagnose: "यह {name} लगता है। {step}",
    helpline: "किसान कॉल सेंटर 1800-180-1551 पर मुफ्त में कभी भी फोन करें।",
    loss: "फसल बीमा के लिए 72 घंटे के अंदर नुकसान की फोटो लें। रिकॉर्ड बनाने के लिए फसल नुकसान खोलें।",
    chat: "आम सवालों के जवाब के लिए सर्वर पर AI की चाबी चाहिए। आप भाव, बारिश, सिंचाई या बीमार फसल के बारे में पूछ सकते हैं।",
    unclear: "माफ कीजिए, समझ नहीं आया। आप पूछ सकते हैं, जैसे: कल बारिश होगी?",
    risk_none: "आपकी फसल के लिए मौसम का कोई खतरा नहीं है।",
    risk_some: "{threat} से सावधान रहें।",
    wait: "अभी रुकिए, भाव बढ़ सकता है",
    sell: "अभी बेच सकते हैं",
    no_water: "इस हफ्ते सिंचाई की ज़रूरत नहीं।",
  },
};

export function mockVoice(body: VoiceRequest, audio: string | null): VoiceReply {
  const ctx: VoiceContext = { ...(body.context ?? {}) };
  const text = body.text;
  const lang = body.lang;
  const R = lang === "hi" || lang === "hne" ? REPLY.hi : REPLY.en;
  const fill = (key: string, vars: Record<string, string | number> = {}) =>
    Object.entries(vars).reduce((s, [k, v]) => s.split(`{${k}}`).join(String(v)), R[key] ?? key);

  let intent: VoiceReply["intent"] | null = INTENT_WORDS.find(([, re]) => re.test(text))?.[0] ?? null;
  const crop = detectCrop(text) ?? (ctx.crop as string | null | undefined) ?? null;
  const state = (ctx.state as string) || body.state || "";
  const district = (ctx.district as string) || body.district || "";
  // a short follow-up ("wheat", "Raipur") continues the last question
  if (!intent && ctx.last_intent && ctx.last_intent !== "unclear") intent = ctx.last_intent as VoiceReply["intent"];
  const it: VoiceReply["intent"] = intent ?? "unclear";
  Object.assign(ctx, { crop, state: state || null, district: district || null, last_intent: it });
  const reply = (r: string, extra: Partial<VoiceReply> = {}): VoiceReply => ({
    intent: it,
    slots: { crop, state: state || null, district: district || null },
    reply: r,
    audio,
    need: null,
    card: null,
    goto: null,
    context: ctx,
    ai: false,
    ...extra,
  });

  const needsCrop = it === "market" || it === "weather" || it === "water";
  if (needsCrop && !crop) return reply(fill("need_crop"), { need: "crop" });
  if ((needsCrop || it === "helpline") && !(state && district)) return reply(fill("need_place"), { need: "place" });
  const name = crop ? crop.charAt(0).toUpperCase() + crop.slice(1) : "";

  switch (it) {
    case "market": {
      const m = mockMarket(isMarketCrop(crop) ? crop : "rice", state, district);
      const verdict = fill(m.advice === "wait" ? "wait" : "sell");
      return reply(fill("market", { crop: name, district, verdict, price: m.current?.price ?? "–" }), { card: { type: "market", data: m } });
    }
    case "weather":
    case "water": {
      const w = mockWeather(WX_NATURAL[crop ?? ""] ?? "none", crop ?? "rice", state, district);
      const rain = Math.round((w.days ?? []).reduce((a, d) => a + d.rain_mm, 0));
      const top = (w.alerts ?? [])[0];
      const risk = top ? fill("risk_some", { threat: top.threat.replace(/_/g, " ") }) : fill("risk_none");
      const next = w.irrigation?.next;
      const water = next ? `${next.date}: ${next.amount_mm} mm, ${next.litres_per_acre} L/acre.` : fill("no_water");
      return it === "weather"
        ? reply(fill("weather", { crop: name, district, rain, risk }), { card: { type: "weather", data: w } })
        : reply(fill("water", { crop: name, district, water }), { card: { type: "water", data: w } });
    }
    case "diagnose": {
      const r = mockResult("text", lang, { state, district });
      const step = (r.treatment ?? "").split("\n")[0];
      return reply(fill("diagnose", { name: r.diagnosis?.name ?? "", step }), { card: { type: "diagnose", data: r } });
    }
    case "photo":
      return reply(fill("photo"), { need: "photo", goto: "check" });
    case "helpline":
      return reply(fill("helpline"), { card: { type: "helpline", data: mockHelpline(state, district) } });
    case "loss":
      return reply(fill("loss"), { goto: "loss" });
    default:
      return reply(fill(it === "chat" ? "chat" : "unclear"));
  }
}

/** A synthetic leaf photo, so the photo well and the drone's scan window can be checked without a camera. */
export async function mockLeafPhoto(): Promise<File> {
  const c = document.createElement("canvas");
  c.width = 960;
  c.height = 720;
  const g = c.getContext("2d")!;
  g.fillStyle = "hsl(95 25% 28%)";
  g.fillRect(0, 0, c.width, c.height);
  g.save();
  g.translate(480, 360);
  g.rotate(-0.5);
  g.fillStyle = "hsl(100 45% 38%)";
  g.beginPath();
  g.ellipse(0, 0, 360, 170, 0, 0, Math.PI * 2);
  g.fill();
  g.strokeStyle = "hsl(90 40% 62%)";
  g.lineWidth = 6;
  g.beginPath();
  g.moveTo(-360, 0);
  g.lineTo(360, 0);
  g.stroke();
  const spots = [
    [-150, -60, 26], [-40, 70, 34], [90, -40, 22], [190, 50, 30], [-230, 40, 18], [30, -95, 16],
  ];
  for (const [x, y, r] of spots) {
    g.fillStyle = "hsl(52 70% 55%)";
    g.beginPath();
    g.arc(x, y, r + 10, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = "hsl(25 45% 22%)";
    g.beginPath();
    g.arc(x, y, r, 0, Math.PI * 2);
    g.fill();
  }
  g.restore();
  const blob = await new Promise<Blob>((res) => c.toBlob((b) => res(b!), "image/jpeg", 0.86));
  return new File([blob], "mock-leaf.jpg", { type: "image/jpeg" });
}

let tone: string | null = null;
/** A short soft tone as a WAV object URL, standing in for the spoken advice. */
function toneUrl(): string {
  if (tone) return tone;
  const rate = 8000;
  const secs = 6;
  const n = rate * secs;
  const buf = new ArrayBuffer(44 + n * 2);
  const v = new DataView(buf);
  const w = (o: number, s: string) => [...s].forEach((ch, i) => v.setUint8(o + i, ch.charCodeAt(0)));
  w(0, "RIFF");
  v.setUint32(4, 36 + n * 2, true);
  w(8, "WAVE");
  w(12, "fmt ");
  v.setUint32(16, 16, true);
  v.setUint16(20, 1, true);
  v.setUint16(22, 1, true);
  v.setUint32(24, rate, true);
  v.setUint32(28, rate * 2, true);
  v.setUint16(32, 2, true);
  v.setUint16(34, 16, true);
  w(36, "data");
  v.setUint32(40, n * 2, true);
  for (let i = 0; i < n; i++) {
    const env = Math.min(1, i / 800, (n - i) / 800);
    v.setInt16(44 + i * 2, Math.sin((2 * Math.PI * 330 * i) / rate) * 2500 * env, true);
  }
  tone = URL.createObjectURL(new Blob([buf], { type: "audio/wav" }));
  return tone;
}
