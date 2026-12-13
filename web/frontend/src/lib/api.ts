// Types and HTTP calls for the Fasal Clinic backend (web/API.md is the source of truth).
import type { StageKey } from "@/figure/types";

export interface Language {
  code: string;
  name: string;
  native: string;
  script?: string;
  whisper?: string | null;
}
export type Strings = Record<string, string>;
export interface SeasonCrop {
  crop: string;
  sowing?: string;
  watch?: string[];
  harvest?: string;
}
export interface Season {
  name: string;
  key: string;
  crops: SeasonCrop[];
}
export interface Meta {
  languages: Language[];
  more_languages_soon?: boolean;
  strings: Record<string, Strings>;
  states: Record<string, string[]>;
  season: Season | null;
}

export interface Diagnosis {
  label: string;
  name: string;
  confidence: number;
  source?: string | null;
  uncertain: boolean;
  invalid_image: boolean;
  top3?: { label: string; name: string; confidence: number }[];
}
export interface Violation {
  name: string;
  status?: string;
  reason?: string;
}
export interface Alternative {
  for?: string;
  name: string;
  type?: string;
  dosage?: string;
  source?: string;
}
export interface Compliance {
  allowed: boolean;
  risk_level?: string;
  violations: (Violation | string)[];
  disclaimers?: string[];
  alternatives?: Alternative[];
}
export interface Weather {
  temp_c?: number | null;
  rain_mm?: number | null;
  humidity?: number | null;
  wind_speed?: number | null;
  desc?: string | null;
  source?: string | null;
}
export interface Market {
  crop?: string;
  modal_price?: number | null;
  msp?: number | null;
  mandi?: string | null;
  distance_km?: number | null;
  trend?: "up" | "down" | "stable" | null;
}
/* ── "Sell or wait" and the crop-loss record (docs/MARKET_AND_LOSS.md §4) ── */
export type Advice = "sell" | "wait" | "sell_at_msp" | "sell_soon" | "no_data";
/** A reason sentence: `key` is a string key, `vars` fill its {placeholders}. `month` is 1–12. */
export interface MarketReason {
  key: string;
  vars?: Record<string, string | number>;
}
export interface MarketAdvice {
  crop: string;
  commodity?: string | null;
  state?: string | null;
  district?: string | null;
  unit?: string | null;
  /** `as_of` is a date, or "YYYY-MM" when only a monthly price exists. */
  current?: { price: number; as_of: string; level?: "district" | "state" | string; source?: "ceda" | "import" | string } | null;
  msp?: number | null;
  /** Monthly modal prices, oldest first; `month` is "YYYY-MM". */
  history?: { month: string; modal: number }[] | null;
  /** Per calendar month (1–12): the spread of modal / that year's mean. Months with too little data are left out. */
  season_band?: { month: number; p25: number; median: number; p75: number }[] | null;
  usual_now?: number | null;
  outlook?: {
    best_month?: number | null;
    typical_change_pct?: number | null;
    changes?: { month: number; months_ahead: number; change_pct: number }[] | null;
  } | null;
  advice: Advice;
  wait_weeks?: number | null;
  reasons?: MarketReason[] | null;
  best_mandi?: { district: string; price: number } | null;
  /** a trader's offer the farmer mentioned, checked against today's rate */
  offer?: { price: number; verdict: "fair" | "low" | "below_msp" | string; gap?: number | null; pct?: number | null; reference?: number | null } | null;
  /** today's mandis (live data.gov.in feed), best first */
  markets?: { market: string; district?: string | null; price: number }[] | null;
  data_as_of?: string | null;
  sources?: { name: string; url?: string }[] | null;
}
export interface ClaimIntimation {
  text: string;
  text_en: string;
  lang: string;
  helpline: string;
  blanks: string[];
}

export interface LossRecord {
  intimation?: ClaimIntimation | null;
  record_id: string;
  created_at: string;
  location?: { lat: number; lon: number; source: "photo" | "device" | "district" | string; accuracy_m?: number | null } | null;
  state?: string | null;
  district?: string | null;
  crop?: string | null;
  season?: "kharif" | "rabi" | "zaid" | string | null;
  cause?: { type: "disease" | "pest" | "weather" | "unknown" | string; name?: string | null } | null;
  /** Only for a confident disease or pest diagnosis. */
  damage_pct?: { low: number; high: number } | null;
  ai_confidence?: number | null;
  photo?: { sha256?: string; taken_at?: string | null; width?: number; height?: number } | null;
  /** Capture time + 72 hours: PMFBY's window for reporting localized damage. */
  report_by: string;
  helpline?: string | null;
  evidence_pdf_url?: string | null;
  cropic_json_url?: string | null;
}

/* ── Weather risk alerts, rain outlook and irrigation (docs/WEATHER_AND_WATER.md §5) ── */
/** A text item: a string key and the values for its {placeholders}. */
export type TextItem = MarketReason;
export interface WxDay {
  date: string;
  rain_mm: number;
  /** 0–100 */
  rain_chance?: number | null;
  tmax?: number | null;
  tmin?: number | null;
}
export interface WxAlert {
  id: string;
  crop?: string;
  /** blast, brown_spot, blb, late_blight, early_blight, yellow_rust, powdery_mildew, whitefly, armyworm, bollworm, heat, frost, heavy_rain */
  threat: string;
  type?: "disease" | "pest" | "weather" | string;
  level: "high" | "medium";
  from: string;
  to: string;
  reasons?: TextItem[] | null;
  action?: TextItem | null;
}
export interface WxRain {
  past30_mm?: number | null;
  normal30_mm?: number | null;
  departure_pct?: number | null;
  category?: "large_excess" | "excess" | "normal" | "deficient" | "large_deficient" | string | null;
  dry_spell?: boolean;
  advice?: TextItem[] | null;
}
export interface WxPlanDay {
  date: string;
  action: "irrigate" | "skip_rain" | "none" | string;
  amount_mm?: number | null;
  reason_key?: string | null;
}
export interface WxIrrigation {
  soil?: string;
  stage?: string;
  plan?: WxPlanDay[] | null;
  next?: { date: string; amount_mm: number; litres_per_acre: number } | null;
  summary?: TextItem | null;
  paddy?: boolean;
}
export interface WeatherAdvice {
  available: boolean;
  as_of?: string | null;
  location?: { district?: string | null; lat?: number | null; lon?: number | null } | null;
  days?: WxDay[] | null;
  alerts?: WxAlert[] | null;
  rain?: WxRain | null;
  irrigation?: WxIrrigation | null;
  sources?: { name: string; url?: string }[] | null;
}
export type Soil = "sandy" | "loam" | "clay";
export type Stage = "early" | "mid" | "late";
export interface WeatherQuery {
  crop: string;
  state: string;
  district: string;
  lang: string;
  lat?: number;
  lon?: number;
  soil?: Soil;
  stage?: Stage;
}

export interface ResultData {
  status?: string;
  lang: string;
  elapsed?: number;
  has_image: boolean;
  diagnosis: Diagnosis | null;
  crop: string | null;
  severity: string | null;
  yield_loss: string | null;
  treatment: string | null;
  recommendations: string[] | null;
  compliance: Compliance | null;
  weather: Weather | null;
  market: Market | null;
  market_advice?: MarketAdvice | null;
  loss_record?: LossRecord | null;
  weather_advice?: WeatherAdvice | null;
  health: { before: number; after: number } | null;
  final_response?: string | null;
  audio_url: string | null;
  pdf_url: string | null;
}

/** Optional /api/diagnose fields, sent only when the farmer turned on "Add my location". */
export interface DeviceFix {
  lat: number;
  lon: number;
  /** metres */
  accuracy: number;
}

export type StreamEvent =
  | { type: "start"; stages: StageKey[]; has_image: boolean }
  | { type: "stage"; stage: StageKey; state: "done" | "skipped"; t?: number; data?: Record<string, unknown> }
  | { type: "result"; data: ResultData }
  | { type: "error"; code: "timeout" | "failed" | "bad_image" | string; message?: string };

export interface Helpline {
  national: { key: string; number: string; desc: string }[];
  kvk: { name: string; district?: string; phone?: string | null } | null;
}
export type LocateResult = { state: string; district: string; source?: string } | { error: string; message?: string };
export type TranscribeResult = { text?: string; error?: string; message?: string; lang?: string | null };
export type FollowupResult = { answer: string | null; available: boolean; error?: string };

/* ── Voice-first (docs/VOICE_API.md) ── */
/** GET /api/voice/status: `stt` = server transcription is set up; `llm` = an LLM words the replies. */
export interface VoiceStatus {
  stt: boolean;
  llm: boolean;
  tts: boolean;
  stt_model?: string | null;
  llm_model?: string | null;
}
export type VoiceIntent = "diagnose" | "photo" | "market" | "weather" | "water" | "loss" | "helpline" | "chat" | "unclear" | "distress" | "repeat";
/** What the last reply knew (crop, place, last intent); sent back unchanged with the next turn. */
export interface VoiceContext {
  crop?: string | null;
  state?: string | null;
  district?: string | null;
  last_intent?: string | null;
  [k: string]: unknown;
}
export interface VoiceTurn {
  role: "farmer" | "assistant";
  content: string;
}
export interface VoiceRequest {
  text: string;
  lang: string;
  state?: string;
  district?: string;
  context?: VoiceContext | null;
  history?: VoiceTurn[];
  /** the language the farmer actually spoke (server speech detection): the reply follows it */
  heard_lang?: string;
}
export type VoiceCard =
  | { type: "market"; data: MarketAdvice }
  | { type: "weather" | "water"; data: WeatherAdvice }
  | { type: "diagnose"; data: ResultData }
  | { type: "helpline"; data: Helpline }
  | { type: "distress"; data: DistressCard }
  | { type: "loss"; data: LossCard };

/* ── Safety net and crop-loss help (voice cards) ── */
export interface DistressCard {
  numbers: { key: string; name: string; number: string; tel: string }[];
  primary_tel: string;
}
export type StormKind = "hail" | "heavy_rain" | "strong_wind" | "thunderstorm";
export interface StormEvent {
  date: string;
  kind: StormKind | string;
  value?: number | null;
  unit?: string | null;
}
export interface LossCard {
  intimation?: ClaimIntimation | null;
  events: StormEvent[];
  hours_left: number | null;
  deadline: string | null;
  helpline: string;
  steps: string[];
  claim: { id: string; status: string; created: string } | null;
  place?: string | null;
}
export interface StormCheck {
  events: StormEvent[];
  notice: string | null;
  audio: string | null;
}

/** GET /api/voice/welcome: the spoken greeting; null when the server has no such route. */
export async function fetchWelcome(lang: string): Promise<{ text: string; audio: string | null } | null> {
  try {
    const res = await fetch(`/api/voice/welcome?${new URLSearchParams({ lang })}`);
    if (!res.ok) return null;
    const r = (await res.json()) as { text?: string; audio?: string | null };
    return r && typeof r.text === "string" ? { text: r.text, audio: r.audio || null } : null;
  } catch {
    return null;
  }
}

/** GET /api/storm-check: hail / heavy rain / strong wind in the last days at this place, and a spoken notice. */
export async function fetchStormCheck(state: string, district: string, lang: string): Promise<StormCheck | null> {
  try {
    const res = await fetch(`/api/storm-check?${new URLSearchParams({ state, district, lang })}`);
    if (!res.ok) return null;
    const r = (await res.json()) as Partial<StormCheck>;
    return { events: Array.isArray(r.events) ? r.events : [], notice: r.notice || null, audio: r.audio || null };
  } catch {
    return null;
  }
}
export interface VoiceReply {
  intent: VoiceIntent;
  slots?: Record<string, string | null> | null;
  /** short spoken answer in the farmer's language */
  reply: string;
  /** TTS of `reply`; null when TTS failed (the page then speaks it with the browser's voice) */
  audio: string | null;
  need: "crop" | "place" | "photo" | null;
  card: VoiceCard | null;
  goto: "check" | "weather" | "market" | "loss" | "help" | null;
  context: VoiceContext | null;
  ai?: boolean;
}

export interface Backend {
  meta(): Promise<Meta>;
  helpline(state: string, district: string, lang: string): Promise<Helpline>;
  locate(lat?: number, lon?: number): Promise<LocateResult>;
  transcribe(audio: Blob, filename: string, lang: string): Promise<TranscribeResult>;
  followup(question: string, lang: string, context: unknown): Promise<FollowupResult>;
  /** GET /api/market: the "Sell or wait" advice alone, before any diagnosis. `offline` never touches the network. */
  market(crop: string, state: string, district: string, opts?: { signal?: AbortSignal; offline?: boolean }): Promise<MarketAdvice>;
  /** GET /api/weather-advice: risk alerts, rain outlook and the irrigation plan for a crop and place. */
  weatherAdvice(q: WeatherQuery, signal?: AbortSignal): Promise<WeatherAdvice>;
  /** Streams /api/diagnose. Always ends with exactly one result or error event. */
  diagnose(form: FormData, onEvent: (ev: StreamEvent) => void, signal: AbortSignal): Promise<void>;
  /** GET /api/voice/status: which speech-to-text path the page should use. */
  voiceStatus(): Promise<VoiceStatus>;
  /** POST /api/voice: one spoken (or typed) turn in, the reply, its audio and a card out. */
  voice(body: VoiceRequest, signal?: AbortSignal): Promise<VoiceReply>;
}

/** Cards may carry the payload as its endpoint returns it ({market_advice: …} / {weather_advice: …}): unwrap it. */
export function normalizeVoiceReply(r: VoiceReply): VoiceReply {
  const card = r.card as { type?: string; data?: Record<string, unknown> } | null;
  if (card?.data && typeof card.data === "object") {
    const inner = card.data.market_advice ?? card.data.weather_advice ?? card.data.result;
    if (inner && typeof inner === "object") card.data = inner as Record<string, unknown>;
  }
  return { ...r, reply: r.reply ?? "", audio: r.audio || null, need: r.need ?? null, goto: r.goto ?? null, context: r.context ?? null, card: (card?.type && card.data ? card : null) as VoiceCard | null };
}

async function getJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok && res.status !== 400) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as T;
}

export const httpBackend: Backend = {
  meta: () => getJson<Meta>("/api/meta"),
  helpline: (state, district, lang) =>
    getJson<Helpline>(`/api/helpline?${new URLSearchParams({ state, district, lang })}`),
  locate: (lat, lon) =>
    getJson<LocateResult>(
      lat != null && lon != null ? `/api/locate?${new URLSearchParams({ lat: String(lat), lon: String(lon) })}` : "/api/locate",
    ),
  transcribe: (audio, filename, lang) => {
    const fd = new FormData();
    fd.append("audio", audio, filename);
    fd.append("lang", lang);
    return getJson<TranscribeResult>("/api/transcribe", { method: "POST", body: fd });
  },
  followup: (question, lang, context) =>
    getJson<FollowupResult>("/api/followup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, lang, context }),
    }),
  async market(crop, state, district, opts) {
    const q = new URLSearchParams({ crop, state, district });
    if (opts?.offline) q.set("offline", "true");
    const res = await fetch(`/api/market?${q}`, { signal: opts?.signal });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const body = (await res.json()) as MarketAdvice | { market_advice: MarketAdvice };
    const m = "market_advice" in body ? body.market_advice : body;
    if (!m || typeof m.advice !== "string") throw new Error("no market advice");
    return m;
  },
  async weatherAdvice(q, signal) {
    const p = new URLSearchParams({ crop: q.crop, state: q.state, district: q.district, lang: q.lang });
    if (q.lat != null && q.lon != null) {
      p.set("lat", q.lat.toFixed(4));
      p.set("lon", q.lon.toFixed(4));
    }
    if (q.soil) p.set("soil", q.soil);
    if (q.stage) p.set("stage", q.stage);
    const res = await fetch(`/api/weather-advice?${p}`, { signal });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const body = (await res.json()) as WeatherAdvice | { weather_advice: WeatherAdvice };
    const w = "weather_advice" in body ? body.weather_advice : body;
    if (!w || typeof w.available !== "boolean") throw new Error("no weather advice");
    return w;
  },
  async voiceStatus() {
    const res = await fetch("/api/voice/status");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return (await res.json()) as VoiceStatus;
  },
  async voice(body, signal) {
    const res = await fetch("/api/voice", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const r = (await res.json()) as VoiceReply | { error: string };
    if (!r || "error" in r || typeof r.reply !== "string") throw new Error("no voice reply");
    return normalizeVoiceReply(r);
  },
  async diagnose(form, onEvent, signal) {
    let terminal = false;
    const emit = (ev: StreamEvent) => {
      if (terminal) return;
      if (ev.type === "result" || ev.type === "error") terminal = true;
      onEvent(ev);
    };
    const handleLine = (raw: string) => {
      const line = raw.trim();
      if (!line) return;
      try {
        emit(JSON.parse(line) as StreamEvent);
      } catch {
        /* a malformed line is skipped; a missing terminal event becomes "failed" below */
      }
    };
    try {
      const res = await fetch("/api/diagnose", { method: "POST", body: form, signal });
      if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      let buf = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += value;
        let i: number;
        while ((i = buf.indexOf("\n")) >= 0) {
          handleLine(buf.slice(0, i));
          buf = buf.slice(i + 1);
        }
      }
      handleLine(buf); // a last line without its newline
    } catch (err) {
      if (signal.aborted) return;
      emit({ type: "error", code: "failed", message: String(err) });
      return;
    }
    if (!signal.aborted) emit({ type: "error", code: "failed", message: "stream closed without a result" });
  },
};
