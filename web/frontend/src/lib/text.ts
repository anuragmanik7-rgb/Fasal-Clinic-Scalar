// UI copy comes from GET /api/meta `strings` (utils/i18n.py WEB_STRINGS).
// These English fallbacks cover only keys WEB_STRINGS does not have yet; move them there to localize them.
import type { Advice, Alternative, Compliance, MarketAdvice, MarketReason, ResultData, Violation } from "./api";
import { VF_STRINGS } from "./vf-strings";

export const FALLBACK_STRINGS: Record<string, string> = {
  pick_place: "Choose your state and district above to see advice for your farm.",
  theme_dark: "Dark",
  theme_light: "Light",
  close: "Close",
  speak_no_key: "Voice typing is not set up here. Please type instead.",
  state_waiting: "Waiting",
  state_working: "Working",
  state_done: "Done",
  state_stopped: "Stopped",
  w_temp: "Temperature",
  w_rain: "Rain",
  w_humidity: "Humidity",
  w_wind: "Wind",
  trend_up: "Rising",
  trend_down: "Falling",
  trend_stable: "Steady",
  meta_failed: "Fasal Clinic could not load. Check your connection and try again.",
  retry: "Try again",
  classic: "Old version",

  // "Sell or wait" and the crop-loss record (docs/MARKET_AND_LOSS.md §5; the backend adds these in all 11 languages)
  market_title: "Sell or wait",
  advice_sell: "Sell now",
  advice_wait: "Wait about {weeks} weeks",
  advice_sell_at_msp: "Sell at the government procurement centre",
  advice_sell_soon: "Sell soon, this crop does not keep",
  advice_no_data: "No recent mandi prices for this crop here",
  reason_above_usual: "Today's price is {pct}% above the usual for {month}.",
  reason_below_usual: "Today's price is {pct}% below the usual for {month}.",
  reason_rise_ahead: "Prices here usually rise about {pct}% by {month}.",
  reason_fall_ahead: "Prices here usually fall about {pct}% by {month}.",
  reason_below_msp: "The mandi price is below the MSP of ₹{msp}.",
  price_now: "Price now",
  price_usual: "Usual for this month",
  best_mandi: "Better price in {district}: ₹{price}",
  chart_label: "Mandi price, last 2 years",
  chart_band: "Usual range",
  msp_line: "MSP",
  data_note: "Mandi prices up to {date}, from CEDA (Ashoka University) and AGMARKNET",
  loss_title: "Crop loss record",
  loss_lead: "Keep this as evidence if you claim crop insurance (PMFBY).",
  loss_record_id: "Record number",
  loss_when: "Photo taken",
  loss_where: "Location",
  loss_where_photo: "from photo",
  loss_where_device: "from your phone",
  loss_where_district: "district centre (approximate)",
  loss_cause: "Cause",
  loss_damage: "Estimated damage",
  loss_report_by: "Report by",
  loss_report_note: "Tell your insurer within 72 hours of the damage.",
  loss_download: "Download claim evidence (PDF)",
  loss_call: "Call crop insurance helpline 14447",
  loss_disclaimer: "This is an AI estimate, not an official loss assessment.",
  loss_add_location: "Add my location to the loss record",
  month_1: "January",
  month_2: "February",
  month_3: "March",
  month_4: "April",
  month_5: "May",
  month_6: "June",
  month_7: "July",
  month_8: "August",
  month_9: "September",
  month_10: "October",
  month_11: "November",
  month_12: "December",

  // Section tabs (the "Sell or wait" tab reuses market_title)
  nav_check: "Check crop",
  nav_loss: "Crop loss",
  nav_help: "Help",
  loss_empty_title: "No crop loss record yet",
  loss_empty_body: "Take a photo of the damaged crop. Fasal Clinic will make a record you can show for crop insurance.",
  loss_empty_cta: "Take a photo",
  slip_market_link: "See prices and advice",
  slip_loss_link: "Open crop loss record",

  // Weather & water (docs/WEATHER_AND_WATER.md §6; the backend adds these in all 11 languages)
  nav_weather: "Weather & water",
  alerts_title: "Risk alerts for your crop",
  alerts_none: "No weather risks for {crop} in the next 7 days",
  alert_level_high: "High risk",
  alert_level_medium: "Watch",
  threat_blast: "Blast",
  threat_brown_spot: "Brown spot",
  threat_blb: "Bacterial leaf blight",
  threat_late_blight: "Late blight",
  threat_early_blight: "Early blight",
  threat_yellow_rust: "Yellow rust",
  threat_powdery_mildew: "Powdery mildew",
  threat_whitefly: "Whitefly and leaf curl",
  threat_armyworm: "Fall armyworm",
  threat_bollworm: "Bollworm",
  threat_heat: "Heat stress",
  threat_frost: "Cold and frost",
  threat_heavy_rain: "Heavy rain",
  why_humid_nights: "{days} humid nights between {from} and {to}",
  why_humid_days: "{days} warm, humid days between {from} and {to}",
  why_rain_wind: "{mm} mm of rain with wind up to {wind} km/h on {date}",
  why_hot_dry: "{days} hot, dry days between {from} and {to}",
  why_mild_dry: "{days} dry, mild days between {from} and {to}",
  why_heat: "Up to {temp}°C on {date}",
  why_cold: "Down to {temp}°C on {date}",
  why_heavy_rain: "{mm} mm of rain expected on {date}",
  why_rain_3days: "{mm} mm of rain in 3 days from {from}",
  act_blast: "Keep a fungicide ready; spray tricyclazole 75 WP 0.6 g/L before {date}.",
  act_brown_spot: "Spray mancozeb 75 WP 2.5 g/L if spots spread; do not add extra urea.",
  act_blb: "Drain standing water and hold back urea until the rain passes.",
  act_late_blight: "Spray mancozeb 75 WP 2.5 g/L before {date}; repeat after 7 days if it stays wet.",
  act_early_blight: "Remove spotted lower leaves; spray mancozeb 75 WP 2.5 g/L if spots spread.",
  act_yellow_rust: "Look for yellow stripes on leaves; spray propiconazole 25 EC 1 ml/L at the first sign.",
  act_powdery_mildew: "Spray wettable sulphur 80 WP 2 g/L at the first white patches.",
  act_whitefly: "Hang yellow sticky traps, 10 per acre; spray neem oil 5 ml/L in the evening.",
  act_armyworm: "Check the leaf whorls every 3 days; spray emamectin benzoate 5 SG 0.4 g/L at the first damage.",
  act_bollworm: "Set up pheromone traps, 5 per acre, and check the bolls twice a week.",
  act_heat: "Water in the evening and do not spray in the afternoon until {date}.",
  act_frost: "Give a light irrigation on the evening of {date} and keep the field moist.",
  act_heavy_rain: "Do not spray before {date}; clear the drains.",
  rain_title: "Rain outlook",
  rain_next7: "Next 7 days",
  rain_chance: "Chance of rain",
  rain_past30: "Last 30 days",
  rain_normal: "Normal",
  rain_vs_normal: "{pct}% {above|below} normal",
  rain_above: "above",
  rain_below: "below",
  rain_cat_large_excess: "Large excess",
  rain_cat_excess: "Excess",
  rain_cat_normal: "Normal",
  rain_cat_deficient: "Deficient",
  rain_cat_large_deficient: "Large deficient",
  dry_spell_title: "Dry spell ahead",
  dry_mulch: "Mulch the soil to save moisture.",
  dry_protect: "Give a protective irrigation at flowering.",
  dry_delay_sowing: "Wait for 25 mm of rain before you sow.",
  dry_varieties: "Choose short-duration or drought-tolerant varieties.",
  water_title: "When to water",
  soil_label: "Soil",
  soil_sandy: "Sandy",
  soil_loam: "Loam",
  soil_clay: "Clay",
  stage_label: "Crop stage",
  stage_early: "Early",
  stage_mid: "Middle",
  stage_late: "Late",
  irrigate_on: "Water on {day}: about {mm} mm, {litres} litres per acre",
  skip_rain: "Skip, rain expected on {day}",
  no_water_needed: "No watering needed this week",
  paddy_water: "Keep 2–5 cm of standing water in the field.",
  awd_tip: "To save water, let the water go down until it is 15 cm below the soil surface, then flood again (alternate wetting and drying).",
  plan_skip: "Skip",
  weather_source_note: "Forecast from Open-Meteo, updated {time}",
  weather_unavailable: "The weather forecast is not available right now. Try again later.",
  fig_risks: "{n} weather risks",
  fig_risk_one: "1 weather risk",
  slip_weather_link: "See weather & water",
};

export type T = (key: string, vars?: Record<string, string>) => string;

export function makeT(all: Record<string, Record<string, string>> | undefined, lang: string): T {
  const cur = all?.[lang] ?? {};
  const en = all?.en ?? {};
  return (key, vars) => {
    let s = cur[key] ?? VF_STRINGS[lang]?.[key] ?? en[key] ?? VF_STRINGS.en[key] ?? FALLBACK_STRINGS[key] ?? key;
    if (vars) for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(v);
    return s;
  };
}

const LEAD = /^\s*(?:[-*•·–—▪●◦►✓✔]+|\(?\d{1,2}[.):]|\p{Extended_Pictographic}️?)\s*/u;

/** Split a treatment text into steps: one per line, without leading bullets, numbers or emoji. */
export function splitSteps(text: string | null | undefined): string[] {
  if (!text) return [];
  return text
    .split(/\r?\n+/)
    .map((line) => {
      let s = line;
      for (let i = 0; i < 4 && LEAD.test(s); i++) s = s.replace(LEAD, "");
      return s.trim();
    })
    .filter((s) => s.length > 1);
}

export function violationName(v: Violation | string): string {
  return typeof v === "string" ? v : v.name;
}

export function alternativeLine(a: Alternative): string {
  return a.dosage ? `${a.name}, ${a.dosage}` : a.name;
}

export function adviceSteps(r: ResultData): string[] {
  const out: string[] = [];
  const seen = new Set<string>();
  const push = (s: string) => {
    const k = s.toLowerCase();
    if (!seen.has(k)) {
      seen.add(k);
      out.push(s);
    }
  };
  if (!r.diagnosis?.invalid_image) splitSteps(r.treatment).forEach(push);
  for (const rec of r.recommendations ?? []) splitSteps(rec).forEach(push);
  const c: Compliance | null = r.compliance;
  if (c && !c.allowed) for (const a of c.alternatives ?? []) push(alternativeLine(a));
  return out;
}

/** True when there is no confident diagnosis to show (text-only, low confidence, or not a leaf). */
export function isUncertain(r: ResultData): boolean {
  const d = r.diagnosis;
  return !d || d.uncertain || d.invalid_image || d.label === "unknown" || d.label === "uncertain_detection";
}

export function numberFmt(lang: string, value: number, digits = 0): string {
  try {
    return new Intl.NumberFormat(`${lang === "hne" ? "hi" : lang}-IN`, {
      maximumFractionDigits: digits,
      minimumFractionDigits: 0,
      numberingSystem: "latn",
    }).format(value);
  } catch {
    return value.toFixed(digits);
  }
}

export function cap(s: string): string {
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
}

/* ── "Sell or wait" copy ─────────────────────────────────────────────── */
/** "2025-10-30" or "2025-10" (a monthly price only): noon local time on that day, or mid-month. */
export function parseDay(s: string | null | undefined): { date: Date; monthly: boolean } | null {
  const m = /^(\d{4})-(\d{2})(?:-(\d{2}))?/.exec(s ?? "");
  if (!m) return null;
  const monthly = !m[3];
  return { date: new Date(+m[1], +m[2] - 1, monthly ? 15 : +m[3], 12), monthly };
}

/** "26 Oct" (or "26 Oct 2025" with the year); a monthly value reads "Oct 2025". */
export function dayLabel(loc: string, s: string | null | undefined, withYear = false): string {
  const p = parseDay(s);
  if (!p) return "";
  const opts: Intl.DateTimeFormatOptions = p.monthly
    ? { month: "short", year: "numeric" }
    : { day: "numeric", month: "short", ...(withYear ? { year: "numeric" } : {}) };
  return new Intl.DateTimeFormat(loc, opts).format(p.date);
}

export function monthName(t: T, n: number): string {
  return Number.isInteger(n) && n >= 1 && n <= 12 ? t(`month_${n}`) : "";
}

/** One reason sentence, or "" when the key is unknown here (a newer server). Month numbers become month names. */
export function reasonText(t: T, r: MarketReason, lang: string): string {
  const vars: Record<string, string> = {};
  for (const [k, v] of Object.entries(r.vars ?? {})) {
    const n = Number(v);
    if (k === "month") vars[k] = monthName(t, n) || String(v);
    else if (Number.isFinite(n) && String(v).trim() !== "") vars[k] = numberFmt(lang, n);
    else vars[k] = String(v);
  }
  const s = t(r.key, vars);
  return s === r.key ? "" : s;
}

/** The verdict line. `wait` without wait_weeks counts the weeks to the middle of the best month. */
export function verdictText(t: T, m: MarketAdvice, lang: string): string {
  const a: Advice = m.advice;
  if (a !== "wait") return t(`advice_${a}`);
  let weeks = m.wait_weeks ?? null;
  const best = m.outlook?.best_month;
  const start = parseDay(m.current?.as_of);
  if (weeks == null && best && start) {
    const from = start.date;
    let to = new Date(from.getFullYear(), best - 1, 15);
    if (to <= from) to = new Date(from.getFullYear() + 1, best - 1, 15);
    weeks = Math.max(1, Math.round((to.getTime() - from.getTime()) / (7 * 864e5)));
  }
  return weeks == null ? t("advice_sell") : t("advice_wait", { weeks: numberFmt(lang, weeks) });
}

/* ── Crop named in the farmer's own words ────────────────────────────── */
/** Crops the market advisor maps to a CEDA commodity (docs/MARKET_AND_LOSS.md §2). */
export const MARKET_CROPS = ["rice", "wheat", "maize", "tomato", "potato", "onion", "cotton", "soybean", "groundnut", "ragi", "sugarcane"] as const;

// Latin words match whole words; Indic words match as substrings (no \b for those scripts).
const CROP_WORDS: Record<(typeof MARKET_CROPS)[number], string[]> = {
  rice: ["rice", "paddy", "dhan", "धान", "चावल", "भात", "ধান", "চাল", "ଧାନ", "ਝੋਨਾ", "ਚੌਲ", "ડાંગર", "ચોખા", "ಭತ್ತ", "ಅಕ್ಕಿ", "వరి", "బియ్యం", "நெல்", "அரிசி"],
  wheat: ["wheat", "gehu", "gehun", "गेहूं", "गेहूँ", "गहू", "গম", "ଗହମ", "ਕਣਕ", "ઘઉં", "ಗೋಧಿ", "గోధుమ", "கோதுமை"],
  maize: ["maize", "makka", "मक्का", "मक्के", "ভুট্টা", "ମକା", "ਮੱਕੀ", "મકાઈ", "ಮೆಕ್ಕೆಜೋಳ", "మొక్కజొన్న", "மக்காச்சோளம்"],
  tomato: ["tomato", "tomatoes", "tamatar", "टमाटर", "पताल", "टोमॅटो", "টমেটো", "ଟମାଟୋ", "ਟਮਾਟਰ", "ટામેટા", "ಟೊಮೇಟೊ", "ಟೊಮ್ಯಾಟೊ", "టమాట", "టమోటా", "தக்காளி"],
  potato: ["potato", "potatoes", "aloo", "aalu", "आलू", "बटाटा", "আলু", "ଆଳୁ", "ਆਲੂ", "બટાકા", "ಆಲೂಗಡ್ಡೆ", "బంగాళాదుంప", "உருளைக்கிழங்கு"],
  onion: ["onion", "onions", "pyaz", "pyaaz", "प्याज", "प्याज़", "कांदा", "পেঁয়াজ", "ପିଆଜ", "ਪਿਆਜ਼", "ડુંગળી", "ಈರುಳ್ಳಿ", "ఉల్లి", "வெங்காயம்"],
  cotton: ["cotton", "kapas", "कपास", "कापूस", "তুলা", "କପା", "ਕਪਾਹ", "કપાસ", "ಹತ್ತಿ", "పత్తి", "பருத்தி"],
  soybean: ["soybean", "soyabean", "soya", "सोयाबीन", "সয়াবিন", "ସୋୟାବିନ", "ਸੋਇਆਬੀਨ", "સોયાબીન", "ಸೋಯಾಬೀನ್", "సోయాబీన్", "சோயா"],
  groundnut: ["groundnut", "peanut", "moongphali", "मूंगफली", "मूँगफली", "भुईमूग", "চিনাবাদাম", "ଚିନାବାଦାମ", "ਮੂੰਗਫਲੀ", "મગફળી", "ಕಡಲೆಕಾಯಿ", "ಶೇಂಗಾ", "వేరుశనగ", "நிலக்கடலை", "வேர்க்கடலை"],
  ragi: ["ragi", "finger millet", "मडुआ", "मंडुआ", "नाचणी", "রাগি", "ମାଣ୍ଡିଆ", "ਰਾਗੀ", "નાગલી", "ರಾಗಿ", "రాగి", "கேழ்வரகு", "ராகி"],
  sugarcane: ["sugarcane", "ganna", "गन्ना", "गन्ने", "আখ", "ଆଖୁ", "ਗੰਨਾ", "શેરડી", "ಕಬ್ಬು", "చెరకు", "கரும்பு"],
};

export const isMarketCrop = (c: string | null | undefined): c is string => !!c && (MARKET_CROPS as readonly string[]).includes(c);

/** The first crop the text names, or null. */
export function detectCrop(text: string): string | null {
  const s = text.toLowerCase();
  if (!s.trim()) return null;
  let best: { crop: string; at: number } | null = null;
  for (const [crop, words] of Object.entries(CROP_WORDS)) {
    for (const w of words) {
      const at = /^[a-z ]+$/.test(w) ? s.search(new RegExp(`\\b${w}\\b`)) : s.indexOf(w);
      if (at >= 0 && (!best || at < best.at)) best = { crop, at };
    }
  }
  return best?.crop ?? null;
}

/** PMFBY-style season label: "Kharif 2026", "Rabi 2026-27", "Zaid 2026". */
export function seasonLabel(season: string | null | undefined, iso: string | null | undefined): string {
  if (!season) return "";
  const d = iso ? new Date(iso) : null;
  if (!d || Number.isNaN(d.getTime())) return cap(season);
  const y = d.getFullYear();
  if (season === "rabi") {
    const start = d.getMonth() >= 10 ? y : y - 1;
    return `Rabi ${start}-${String((start + 1) % 100).padStart(2, "0")}`;
  }
  return `${cap(season)} ${y}`;
}

/* ── Dates on the crop-loss record ───────────────────────────────────── */
export const REPORT_BY_FORMAT: Intl.DateTimeFormatOptions = { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" };

export function formatDate(loc: string, iso: string | null | undefined, opts: Intl.DateTimeFormatOptions): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  try {
    return new Intl.DateTimeFormat(loc, { ...opts, numberingSystem: "latn" }).format(d);
  } catch {
    return d.toLocaleString();
  }
}

/* ── Weather & water ─────────────────────────────────────────────────── */
/** "3 weather risks" (with a singular form when the server has one). */
export function riskCount(t: T, n: number, lang: string): string {
  if (n === 1) {
    const one = t("fig_risk_one");
    if (one !== "fig_risk_one") return one;
  }
  return t("fig_risks", { n: numberFmt(lang, n) });
}

/** "45% below normal": a full sentence key when the server has one, else rain_vs_normal with the direction filled in. */
export function rainVsNormal(t: T, pct: number, lang: string): string {
  const n = numberFmt(lang, Math.abs(pct));
  const dirKey = pct >= 0 ? "rain_above_normal" : "rain_below_normal";
  const whole = t(dirKey, { pct: n });
  if (whole !== dirKey) return whole;
  const dir = t(pct >= 0 ? "rain_above" : "rain_below");
  return t("rain_vs_normal", { pct: n, dir, "above|below": dir });
}
