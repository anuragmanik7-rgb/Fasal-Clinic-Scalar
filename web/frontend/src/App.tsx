import { Camera, RotateCcw, TriangleAlert } from "lucide-react";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import FarmFigure from "@/figure/FarmFigure";
import { STAGE_KEYS, type FigureLabels, type FigureRun, type StageKey, type StageState } from "@/figure/types";
import { httpBackend, type Backend, type DeviceFix, type LossRecord, type Meta, type ResultData, type Soil, type Stage, type StreamEvent, type VoiceCard } from "@/lib/api";
import { go, scrollMemo, useSection } from "@/lib/route";
import { detectCrop, isMarketCrop, makeT, type T } from "@/lib/text";
import { UiContext, isPhoneLayout, recall, scrollBehavior, store, useUi, type Ui } from "@/lib/ui";
import { Header } from "@/components/Header";
import { AskSection, type AskSeed, type CheckState } from "@/components/Ask";
import { SpeakBar } from "@/components/SpeakBar";
import { VoiceStart } from "@/components/VoiceStart";
import { Intro, TOUR, TourCard } from "@/components/Intro";
import { PhoneSection } from "@/components/Phone";
import { PlansSection } from "@/components/Plans";
import { WhatsAppSection } from "@/components/WhatsApp";
import { WhySection } from "@/components/Why";
import { PhotoWell, type PhotoWellHandle } from "@/components/PhotoWell";
import { DescribeField, LossLocationField, OfflineField, PlaceField, QuickChips, SubmitButton } from "@/components/AdviceForm";
import { StageLegend } from "@/components/StageLegend";
import { ResultSlip } from "@/components/ResultSlip";
import { LeafReport } from "@/components/LeafReport";
import { SamplesSection } from "@/components/Samples";
import { MarketSection, type MarketPick } from "@/components/SellOrWait";
import { LossSection } from "@/components/LossRecord";
import { HelpSection } from "@/components/BelowFold";
import { TabBar, TabStrip } from "@/components/Nav";
import { WeatherSection } from "@/components/Weather";
import { cachedWeather, hasHigh, seedFor, weatherKey, type WeatherPick } from "@/lib/weather";

type MockModule = typeof import("@/lib/mock");
type Theme = "light" | "dark";

const params = new URLSearchParams(window.location.search);
const MOCK = params.get("mock") === "1";
const CLIENT_TIMEOUT_MS = 200_000; // the server gives up at 180 s and sends "timeout" itself
// Tabs manage scroll themselves: Check crop comes back where it was, the others start at the top.
if ("scrollRestoration" in history) history.scrollRestoration = "manual";

function initialLang(): string {
  const fromUrl = params.get("lang");
  if (fromUrl) return fromUrl;
  const saved = recall("agribloom.lang");
  if (saved) return saved;
  const nav = (navigator.languages ?? [navigator.language]).map((l) => l.toLowerCase().split("-")[0]);
  return nav.find((c) => ["hi", "mr", "bn", "or", "pa", "gu", "kn", "te", "ta"].includes(c)) ?? "en";
}

const idleStages = (): Record<StageKey, StageState> => ({
  orchestrator: "idle",
  vision: "idle",
  knowledge: "idle",
  compliance: "idle",
  output: "idle",
});

/** A stage finished (or was skipped): record it and light the next station. */
function advance(stages: Record<StageKey, StageState>, stage: StageKey, state: StageState) {
  const next = { ...stages, [stage]: state };
  const i = STAGE_KEYS.indexOf(stage);
  for (let j = i + 1; j < STAGE_KEYS.length; j++) {
    const k = STAGE_KEYS[j];
    if (next[k] === "idle") {
      next[k] = "active";
      break;
    }
    if (next[k] === "active") break;
  }
  return next;
}

export default function App() {
  const [backend, setBackend] = useState<Backend | null>(MOCK ? null : httpBackend);
  const [mock, setMock] = useState<MockModule | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [metaFailed, setMetaFailed] = useState(false);
  const [lang, setLang] = useState(initialLang);
  const [theme, setTheme] = useState<Theme>(() => (document.documentElement.dataset.theme === "dark" ? "dark" : "light"));

  useEffect(() => {
    if (!MOCK) return;
    import("@/lib/mock")
      .then((m) => {
        setMock(m);
        setBackend(m.createMockBackend(params));
      })
      .catch(() => setBackend(httpBackend)); // the single-file build does not ship the mock chunk
  }, []);

  const loadMeta = useCallback(() => {
    if (!backend) return;
    setMetaFailed(false);
    backend
      .meta()
      .then(setMeta)
      .catch(() => setMetaFailed(true));
  }, [backend]);
  useEffect(loadMeta, [loadMeta]);

  // Unknown language code: fall back to English once the list is known.
  useEffect(() => {
    if (meta && !meta.languages.some((l) => l.code === lang)) setLang("en");
  }, [meta, lang]);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  // Follow the system theme until the farmer picks one.
  useEffect(() => {
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const on = () => {
      if (recall("agribloom.theme")) return;
      const th: Theme = mq.matches ? "dark" : "light";
      document.documentElement.dataset.theme = th;
      setTheme(th);
    };
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);

  const chooseTheme = (th: Theme) => {
    document.documentElement.dataset.theme = th;
    setTheme(th);
    store("agribloom.theme", th);
  };
  const chooseLang = (code: string) => {
    setLang(code);
    store("agribloom.lang", code);
  };

  const t = useMemo(() => makeT(meta?.strings, lang), [meta, lang]);
  useEffect(() => {
    if (meta) document.title = `${t("brand")} · ${t("tagline")}`;
  }, [meta, t]);

  if (!meta || !backend) {
    return (
      <div className="mx-auto flex min-h-dvh max-w-page flex-col px-4 pt-6 md:px-6">
        <span className="wordmark">Fasal Clinic</span>
        {metaFailed && (
          <div role="alert" className="mt-10 max-w-xl">
            <p className="t-h3">{t("meta_failed")}</p>
            <div className="mt-4 flex flex-wrap gap-3">
              <button type="button" className="btn btn-primary" onClick={loadMeta}>
                <RotateCcw className="size-5" aria-hidden="true" />
                <span>{t("retry")}</span>
              </button>
              <a className="btn btn-line" href="/classic/">
                {t("classic")}
              </a>
            </div>
          </div>
        )}
      </div>
    );
  }

  const ui: Ui = { t, lang, meta, backend };
  return (
    <UiContext.Provider value={ui}>
      <Page theme={theme} onTheme={chooseTheme} onLang={chooseLang} mock={mock} />
    </UiContext.Provider>
  );
}

interface PageProps {
  theme: Theme;
  onTheme: (t: Theme) => void;
  onLang: (code: string) => void;
  mock: MockModule | null;
}

function Page({ theme, onTheme, onLang, mock }: PageProps) {
  const { t, lang, meta, backend } = useUi();
  const section = useSection();
  const sectionRef = useRef(section);
  const headings = {
    ask: useRef<HTMLHeadingElement>(null),
    check: useRef<HTMLHeadingElement>(null),
    weather: useRef<HTMLHeadingElement>(null),
    market: useRef<HTMLHeadingElement>(null),
    loss: useRef<HTMLHeadingElement>(null),
    help: useRef<HTMLHeadingElement>(null),
    why: useRef<HTMLHeadingElement>(null),
    samples: useRef<HTMLHeadingElement>(null),
    phone: useRef<HTMLHeadingElement>(null),
    plans: useRef<HTMLHeadingElement>(null),
    whatsapp: useRef<HTMLHeadingElement>(null),
  };

  /* ── crop-loss records from this session, newest first ─────────────── */
  const [records, setRecords] = useState<LossRecord[]>([]);
  const addRecord = useCallback((rec: LossRecord | null | undefined) => {
    if (rec) setRecords((rs) => (rs.some((x) => x.record_id === rec.record_id) ? rs : [rec, ...rs]));
  }, []);
  // The Crop loss tab carries a dot until its newest record has been seen.
  const [seen, setSeen] = useState(0);
  if (section === "loss" && seen !== records.length) setSeen(records.length);
  const lossNew = records.length > seen;

  /* ── form ─────────────────────────────────────────────────────────── */
  const [photo, setPhoto] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [place, setPlace] = useState(() => {
    // ?mock=1&state=…&district=… presets the place for development screenshots.
    const s = (MOCK && params.get("state")) || recall("agribloom.state") || "";
    const d = (MOCK && params.get("district")) || recall("agribloom.district") || "";
    return meta.states[s] ? { state: s, district: meta.states[s].includes(d) ? d : meta.states[s][0] } : { state: "", district: "" };
  });
  const [offline, setOffline] = useState(false);
  const ready = !!photo || text.trim().length > 0;

  /* ── "Add my location to the loss record" ─────────────────────────── */
  const [fix, setFix] = useState<DeviceFix | null>(null);
  const [addLoc, setAddLoc] = useState(false);
  const [locState, setLocState] = useState<"idle" | "busy" | "failed">("idle");
  const locAsk = useRef(0); // a late answer to an abandoned request is ignored
  // "Use my location" found GPS coordinates: the switch turns on by default.
  const onFix = useCallback((f: DeviceFix) => {
    locAsk.current++;
    setFix(f);
    setAddLoc(true);
    setLocState("idle");
  }, []);
  const toggleLoc = (on: boolean) => {
    const ask = ++locAsk.current;
    if (!on) {
      setAddLoc(false);
      setLocState("idle");
      return;
    }
    setAddLoc(true);
    if (fix) return;
    // No coordinates yet: ask the phone once.
    if (!navigator.geolocation) {
      setAddLoc(false);
      setLocState("failed");
      return;
    }
    setLocState("busy");
    navigator.geolocation.getCurrentPosition(
      (pos) => locAsk.current === ask && onFix({ lat: pos.coords.latitude, lon: pos.coords.longitude, accuracy: pos.coords.accuracy }),
      () => {
        if (locAsk.current !== ask) return;
        setAddLoc(false);
        setLocState("failed");
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 120000 },
    );
  };

  const choosePhoto = useCallback((f: File | null) => {
    setPhoto(f);
    setPreview((old) => {
      if (old) URL.revokeObjectURL(old);
      return f ? URL.createObjectURL(f) : null;
    });
  }, []);
  const choosePlace = (state: string, district: string) => {
    setPlace({ state, district });
    store("agribloom.state", state || null);
    store("agribloom.district", district || null);
  };

  /* ── run ──────────────────────────────────────────────────────────── */
  const [run, setRun] = useState<FigureRun | null>(null);
  const [times, setTimes] = useState<Partial<Record<StageKey, number>>>({});
  const [result, setResult] = useState<{ data: ResultData; at: Date } | null>(null);
  const [playedId, setPlayedId] = useState(-1);
  const [revealed, setRevealed] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [doneSeq, setDoneSeq] = useState(0); // finished runs, so the Ask screen knows when its photo check is back
  const idRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const runPhotoRef = useRef<string | null>(null);
  const figureRef = useRef<HTMLDivElement>(null);
  const slipRef = useRef<HTMLElement>(null);
  const formRef = useRef<HTMLDivElement>(null);
  const wellRef = useRef<PhotoWellHandle>(null);

  const freshRunPhoto = (f: File | null) => {
    if (runPhotoRef.current) URL.revokeObjectURL(runPhotoRef.current);
    runPhotoRef.current = f ? URL.createObjectURL(f) : null;
    return runPhotoRef.current;
  };

  const submit = useCallback(async () => {
    if (busy || !(photo || text.trim())) return;
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    const id = ++idRef.current;

    setRun({ id, stages: { ...idleStages(), orchestrator: "active" }, data: {}, photoUrl: freshRunPhoto(photo), outcome: null });
    setTimes({});
    setResult(null);
    setRevealed(false);
    setRunError(null);
    setBusy(true);
    if (isPhoneLayout()) requestAnimationFrame(() => figureRef.current?.scrollIntoView({ behavior: scrollBehavior(), block: "start" }));

    const fd = new FormData();
    if (photo) fd.append("image", photo, photo.name || "leaf.jpg");
    fd.append("text", text.trim());
    fd.append("lang", lang);
    fd.append("state", place.state);
    fd.append("district", place.district);
    fd.append("offline", String(offline));
    if (photo && addLoc && fix) {
      fd.append("lat", fix.lat.toFixed(6));
      fd.append("lon", fix.lon.toFixed(6));
      fd.append("accuracy", String(Math.round(fix.accuracy)));
    }

    const onEvent = (ev: StreamEvent) => {
      if (idRef.current !== id) return; // a newer run (or a reset) owns the page now
      if (ev.type === "stage") {
        const state: StageState = ev.state === "skipped" ? "skipped" : "done";
        setRun((r) =>
          r && r.id === id
            ? { ...r, stages: advance(r.stages, ev.stage, state), data: ev.data ? { ...r.data, [ev.stage]: ev.data } : r.data }
            : r,
        );
        if (ev.t != null) setTimes((ts) => ({ ...ts, [ev.stage]: ev.t }));
      } else if (ev.type === "result") {
        setResult({ data: ev.data, at: new Date() });
        addRecord(ev.data.loss_record);
        setMarketPick(null); // the Sell or wait and Weather pickers follow the new diagnosis
        setWeatherPick(null);
        setRun((r) => {
          if (!r || r.id !== id) return r;
          const stages = { ...r.stages };
          for (const k of STAGE_KEYS) if (stages[k] === "active" || stages[k] === "idle") stages[k] = "done";
          return { ...r, stages, outcome: "ok" };
        });
        setBusy(false);
        setDoneSeq((n) => n + 1);
      } else if (ev.type === "error") {
        setRunError(ev.code);
        setRun((r) => (r && r.id === id ? { ...r, outcome: "error" } : r));
        setBusy(false);
        setDoneSeq((n) => n + 1);
      }
    };

    const guard = window.setTimeout(() => {
      if (idRef.current !== id) return;
      ctrl.abort();
      onEvent({ type: "error", code: "timeout" });
    }, CLIENT_TIMEOUT_MS);
    try {
      await backend.diagnose(fd, onEvent, ctrl.signal);
    } finally {
      window.clearTimeout(guard);
    }
  }, [backend, busy, photo, text, lang, place, offline, addLoc, fix, addRecord]);

  const onPlayed = useCallback((id: number) => setPlayedId(id), []);

  // Hold the slip until the figure has played the output station, or 2.5 s after the result, whichever is first.
  useEffect(() => {
    if (!result || revealed || !run) return;
    if (playedId === run.id) {
      setRevealed(true);
      return;
    }
    const h = window.setTimeout(() => setRevealed(true), 2500);
    return () => window.clearTimeout(h);
  }, [result, revealed, playedId, run]);

  const revealedAway = useRef(false);
  useEffect(() => {
    if (!revealed) return;
    if (sectionRef.current !== "check") {
      revealedAway.current = true;
      return;
    }
    const el = slipRef.current;
    if (!el) return;
    const top = el.getBoundingClientRect().top;
    if (isPhoneLayout() || top > window.innerHeight * 0.7) el.scrollIntoView({ behavior: scrollBehavior(), block: "start" });
  }, [revealed]);

  const clearRun = () => {
    abortRef.current?.abort();
    idRef.current++;
    setRun(null);
    setTimes({});
    setResult(null);
    setRevealed(false);
    setRunError(null);
    setBusy(false);
    freshRunPhoto(null);
  };
  const reset = () => {
    clearRun();
    choosePhoto(null);
    setText("");
    formRef.current?.scrollIntoView({ behavior: scrollBehavior(), block: "start" });
  };
  const retake = () => {
    clearRun();
    wellRef.current?.pick();
  };

  /* ── from the Ask screen: a photo check, or a spoken diagnosis shown as the slip ── */
  const runCheck = (f: File, words: string) => {
    clearRun();
    choosePhoto(f);
    if (words.trim()) setText(words.trim());
    setAutoGo(true); // submits once the new photo and words are in state
  };
  const showResult = (data: ResultData) => {
    clearRun();
    const id = ++idRef.current;
    const stages = Object.fromEntries(STAGE_KEYS.map((k) => [k, k === "vision" && !data.has_image ? "skipped" : "done"])) as Record<StageKey, StageState>;
    setRun({ id, stages, data: {}, photoUrl: null, outcome: "ok" });
    setResult({ data, at: new Date() });
    addRecord(data.loss_record);
    setRevealed(true);
  };

  /* ── dev: mock demo states (?mock=1&demo=…, &photo=1) ─────────────── */
  const demoDone = useRef(false);
  const [autoGo, setAutoGo] = useState(false);
  useEffect(() => {
    if (!mock || demoDone.current) return;
    demoDone.current = true;
    const auto = params.get("auto") === "1"; // submit once on load, to watch a whole mock run
    const withPhoto = params.get("photo") === "1";
    if (params.get("coords") === "1") onFix({ lat: 21.27303, lon: 81.60876, accuracy: 18 }); // as if "Use my location" had run
    if (withPhoto || auto) {
      void (withPhoto ? mock.mockLeafPhoto() : Promise.resolve(null)).then((f) => {
        if (f) choosePhoto(f);
        if (auto) {
          setText(t("chip_spots_text"));
          setAutoGo(true);
        }
      });
    }
    const demo = params.get("demo");
    if (!demo) return;
    if (demo.startsWith("wx-")) {
      const v = demo.slice(3) as keyof MockModule["WX_DEMO_CROP"];
      const where = place.state ? place : { state: "Chhattisgarh", district: "Raipur" };
      if (!place.state) setPlace(where);
      setWeatherPick({ crop: mock.WX_DEMO_CROP[v] ?? "rice", ...where, soil: "loam", stage: "mid" });
      if (!location.hash) go("weather");
      return;
    }
    const id = ++idRef.current;
    if (demo.startsWith("result-")) {
      const kind = demo.slice(7) as Parameters<MockModule["mockResult"]>[0];
      const data = mock.mockStageData(kind, lang);
      const stages = Object.fromEntries(STAGE_KEYS.map((k) => [k, k === "vision" && kind === "text" ? "skipped" : "done"])) as Record<StageKey, StageState>;
      setText(t("chip_spots_text"));
      setRun({ id, stages, data, photoUrl: null, outcome: "ok" });
      setTimes({ orchestrator: 0.4, vision: kind === "text" ? undefined : 4.1, knowledge: 6.3, compliance: 6.4, output: 9.4 });
      const res = mock.mockResult(kind, lang, place);
      const earlier = (["sell_at_msp", "wait", "sell"] as const).slice(0, Number(params.get("records") ?? 0)).map((k) => mock.mockResult(k, lang).loss_record);
      setRecords(earlier.filter((r): r is LossRecord => !!r));
      addRecord(res.loss_record);
      setResult({ data: res, at: new Date() });
      setRevealed(true);
    } else if (demo === "running") {
      setText(t("chip_spots_text"));
      setRun({ id, stages: { ...idleStages(), orchestrator: "done", vision: "done", knowledge: "active" }, data: mock.mockStageData("ok", lang), photoUrl: null, outcome: null });
      setTimes({ orchestrator: 1.2, vision: 4.6 });
      setBusy(true);
    } else if (demo.startsWith("error-")) {
      setText(t("chip_spots_text"));
      setRun({ id, stages: { ...idleStages(), orchestrator: "done", vision: "active" }, data: {}, photoUrl: null, outcome: "error" });
      setTimes({ orchestrator: 0.8 });
      setRunError(demo.slice(6));
    }
  }, [mock, lang, t, choosePhoto, onFix, place, addRecord]);
  useEffect(() => {
    if (!autoGo) return;
    setAutoGo(false);
    void submit();
  }, [autoGo, submit]);

  /* ── figure labels ────────────────────────────────────────────────── */
  const labels: FigureLabels = useMemo(
    () => ({
      title: t("fig_title"),
      idle: t("fig_idle"),
      done: t("fig_done"),
      skipped: t("stage_skipped"),
      confidence: t("confidence"),
      safe: t("safety_ok"),
      blocked: t("safety_blocked"),
      risks: t("fig_risks"),
      stages: {
        orchestrator: t("stage_orchestrator"),
        vision: t("stage_vision"),
        knowledge: t("stage_knowledge"),
        compliance: t("stage_compliance"),
        output: t("stage_output"),
      },
    }),
    [t],
  );

  const showSlip = !!result && revealed;

  /* ── Sell or wait: from the last diagnosis, else the saved place ───── */
  const advice = result?.data.market_advice ?? null;
  const [marketPick, setMarketPick] = useState<MarketPick | null>(null);
  const marketDefault = useMemo((): MarketPick => {
    const remembered = (MOCK && params.get("crop")) || recall("agribloom.crop");
    const crop =
      [advice?.crop, result?.data.crop].find(isMarketCrop) ??
      detectCrop(text) ??
      (isMarketCrop(remembered) ? remembered : null) ??
      meta.season?.crops.map((c) => c.crop).find(isMarketCrop) ??
      "rice";
    const st = advice?.state && meta.states[advice.state] ? advice.state : place.state;
    const ds = meta.states[st] ?? [];
    const di = advice?.district && ds.includes(advice.district) ? advice.district : st === place.state && place.district ? place.district : (ds[0] ?? "");
    return { crop, state: st, district: di };
  }, [advice, result, text, meta, place]);

  /* ── Weather & water: the same defaults, plus soil and stage ───────── */
  const [weatherPick, setWeatherPick] = useState<WeatherPick | null>(null);
  const weatherDefault = useMemo((): WeatherPick => {
    const soil = recall("agribloom.soil");
    return {
      crop: result?.data.crop || marketDefault.crop,
      state: marketDefault.state,
      district: marketDefault.district,
      soil: (["sandy", "loam", "clay"].includes(soil ?? "") ? soil : "loam") as Soil,
      stage: "mid" as Stage,
    };
  }, [result, marketDefault]);
  const wxPick = weatherPick ?? weatherDefault;

  /** A voice reply's card opens its section with the same crop and place. */
  const openCard = (card: VoiceCard, where: { crop?: string | null; state?: string | null; district?: string | null }) => {
    const st = where.state && meta.states[where.state] ? where.state : place.state;
    const di = where.district && (meta.states[st] ?? []).includes(where.district) ? where.district : st === place.state ? place.district : (meta.states[st]?.[0] ?? "");
    if (card.type === "market") {
      const m = card.data;
      const crop = isMarketCrop(m.crop) ? m.crop : isMarketCrop(where.crop) ? where.crop : marketDefault.crop;
      setMarketPick({ crop, state: m.state && meta.states[m.state] ? m.state : st, district: m.district || di });
      go("market");
    } else if (card.type === "weather" || card.type === "water") {
      setWeatherPick({ ...wxPick, crop: where.crop || wxPick.crop, state: st, district: di });
      go("weather");
    } else if (card.type === "diagnose") {
      if (result?.data !== card.data) showResult(card.data);
      go("check");
    } else if (card.type === "loss") go("loss");
    else go("help");
  };
  const checkState: CheckState = {
    busy,
    stage: (() => {
      const k = run && !run.outcome ? STAGE_KEYS.find((s) => run.stages[s] === "active") : undefined;
      return k ? t(`stage_${k}`) : null;
    })(),
    result: result?.data ?? null,
    error: runError,
    seq: doneSeq,
  };
  const wxSeed = result?.data.weather_advice ?? null;
  const [, setWxVersion] = useState(0);
  // The tab's laterite dot: a high alert for the selected crop (its answer, else the diagnosis' own).
  const wxHigh = hasHigh(seedFor(wxPick, wxSeed) ?? cachedWeather(weatherKey(wxPick, lang, fix)) ?? wxSeed);

  /* ── tab changes: scroll and focus ─────────────────────────────────── */
  useLayoutEffect(() => {
    const prev = sectionRef.current;
    sectionRef.current = section;
    if (prev === section) return;
    if (section === "ask") window.scrollTo(0, scrollMemo.ask ?? 0); // the conversation comes back where it was
    else if (section !== "check") window.scrollTo(0, 0);
    else if (revealedAway.current && slipRef.current) {
      // the advice arrived while another tab was open: show it
      revealedAway.current = false;
      slipRef.current.scrollIntoView({ block: "start" });
    } else window.scrollTo(0, scrollMemo.check ?? 0);
    headings[section].current?.focus({ preventScroll: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the heading refs are stable
  }, [section]);

  // "Speak first" bars on the other tabs hand the question (or the mic) to the Ask screen
  const [askSeed, setAskSeed] = useState<AskSeed | null>(null);
  const speakFirst = (s: { text?: string; listen?: boolean; heardLang?: string; voice?: boolean }) => {
    setAskSeed({ n: Date.now(), ...s });
    go("ask");
  };
  // first open in this tab: the voice start (one huge mic). Its tap speaks the welcome and then listens
  // hands-free on the Ask screen; "Type instead" just opens the Ask screen. ?start=1 shows it again.
  // Every open or refresh: straight to the Ask screen, speak the welcome and listen (no tap needed).
  // The one-big-mic start screen only with ?start=1 (or ?listen=0 to open quietly).
  const [welcome, setWelcome] = useState(() => params.get("start") === "1");
  const autoListen = params.get("listen") !== "0" && params.get("start") !== "1";
  const closeWelcome = useCallback((speak: boolean) => {
    setWelcome(false);
    try {
      sessionStorage.setItem("fc_welcome_seen", "1");
    } catch {
      /* private mode: show it again next time, that's fine */
    }
    go("ask");
    if (speak) setAskSeed({ n: Date.now(), welcome: true });
  }, []);
  // first visit ever, landing on Ask: a short intro first, then the main menu or a guided tour
  const [intro, setIntro] = useState(() => params.get("intro") === "1" || (autoListen && !recall("fc_intro_seen") && (!location.hash || location.hash.startsWith("#/ask"))));
  const [tour, setTour] = useState<number | null>(null);
  const endIntro = () => {
    setIntro(false);
    store("fc_intro_seen", "1");
  };
  const tourStep = (n: number) => {
    setTour(n);
    go(TOUR[n]);
    window.scrollTo(0, 0);
  };
  const endTour = () => {
    setTour(null);
    closeWelcome(true); // back to Ask: speak the welcome and listen
  };
  useEffect(() => {
    if (autoListen && !intro) closeWelcome(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, on open
  }, []);
  // every tab except Ask opens listening; what the farmer says is answered on the Ask screen
  const speakBar = (id: string) => (
    <SpeakBar key={id} idPrefix={id} quiet={tour != null} onAsk={(text, spoken) => speakFirst({ text, heardLang: spoken?.heardLang, voice: !!spoken })} />
  );

  const takePhoto = () => {
    wellRef.current?.pick(); // inside the click, so the picker may open
    go("check");
  };

  /* ── the fixed bottom bars (phone tab bar, "Get advice"): keep content clear of them ── */
  const barRef = useRef<HTMLDivElement>(null);
  const [barH, setBarH] = useState(0);
  useLayoutEffect(() => {
    const el = barRef.current;
    if (!el) return;
    const measure = () => setBarH(Math.round(el.getBoundingClientRect().height));
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el, { box: "border-box" });
    return () => ro.disconnect();
  }, []);
  const nav = { section, running: busy, lossNew, wxHigh };

  return (
    <div className="min-h-dvh" style={{ paddingBottom: barH }}>
      {intro && (
        <Intro
          onSkip={() => {
            endIntro();
            closeWelcome(true);
          }}
          onTour={() => {
            endIntro();
            tourStep(0);
          }}
        />
      )}
      {tour != null && <TourCard step={tour} bottom={barH} onStep={tourStep} onDone={endTour} />}
      {welcome && <VoiceStart onStart={() => closeWelcome(true)} onType={() => closeWelcome(false)} onLang={onLang} />}
      <Header theme={theme} onTheme={onTheme} onLang={onLang} nav={<TabStrip {...nav} />} />

      <main className="mx-auto w-full max-w-page px-4 md:px-6">
        {/* Voice first on every tab: it opens listening, with typing underneath as the fallback. */}
        {section !== "ask" && section !== "why" && section !== "samples" && section !== "phone" && section !== "plans" && section !== "whatsapp" && speakBar(section)}

        {/* Ask stays mounted too: the conversation, and a reply still speaking, survive a tab change. */}
        <div hidden={section !== "ask"}>
          <AskSection
            active={section === "ask"}
            headingRef={headings.ask}
            place={place}
            onPlace={choosePlace}
            onFix={onFix}
            dockOffset={barH}
            check={checkState}
            onCheck={runCheck}
            onOpenCard={openCard}
            onGo={go}
            seed={askSeed}
          />
        </div>

        {/* Check crop stays mounted while hidden, so its form, a running check and the slip all survive a tab change. */}
        <div hidden={section !== "check"}>
          <div className="grid grid-cols-1 gap-x-6 gap-y-10 pt-6 lg:grid-cols-12 lg:pt-10">
            <div ref={formRef} className="min-w-0 scroll-mt-4 lg:col-span-5 lg:pr-5">
              <h1 ref={headings.check} tabIndex={-1} className="t-display focus-quiet">
                {t("hero_title")}
              </h1>
              <p className="mt-4 max-w-[40ch] text-ink-soft">{t("hero_body")}</p>
              <div className="mt-8 flex flex-col gap-7">
                <DescribeField text={text} onText={setText} />
                <QuickChips text={text} onText={setText} />
                <div>
                  <PhotoWell ref={wellRef} previewUrl={preview} onFile={choosePhoto} />
                  {photo && (
                    <div className="mt-4">
                      <LossLocationField on={addLoc} fix={fix} state={locState} onChange={toggleLoc} />
                    </div>
                  )}
                </div>
                <PlaceField stateName={place.state} district={place.district} onPlace={choosePlace} onFix={onFix} />
                <OfflineField on={offline} onChange={setOffline} />
                <SubmitButton className="hidden lg:block" hintId="need-input" ready={ready} busy={busy} onSubmit={submit} />
              </div>
            </div>

            <div className="min-w-0 lg:col-span-7">
              <div ref={figureRef} className="sticky-fig scroll-mt-3">
                <FarmFigure run={run} labels={labels} onPlayed={onPlayed} />
                <div className="mt-4">
                  <StageLegend run={run} times={times} />
                </div>
                {runError && (
                  <ErrorPanel
                    t={t}
                    code={runError}
                    onRetry={submit}
                    onPhoto={() => {
                      clearRun();
                      wellRef.current?.pick();
                    }}
                  />
                )}
              </div>
            </div>
          </div>

          {showSlip && (
            <div className="mt-12">
              <ResultSlip ref={slipRef} result={result.data} at={result.at} onNew={reset} onRetake={retake} />
              {result.data.has_image && result.data.diagnosis && !result.data.diagnosis.invalid_image && (
                <div className="mt-6">
                  <LeafReport result={result.data} image={preview} at={result.at} />
                </div>
              )}
            </div>
          )}
        </div>

        {section === "weather" && (
          <WeatherSection
            pick={wxPick}
            onPick={setWeatherPick}
            seed={wxSeed}
            fix={fix}
            headingRef={headings.weather}
            onAnswer={() => setWxVersion((v) => v + 1)}
          />
        )}
        {section === "market" && (
          <MarketSection pick={marketPick ?? marketDefault} onPick={setMarketPick} seed={advice} offline={offline} headingRef={headings.market} />
        )}
        {section === "loss" && <LossSection records={records} lang={lang} onTakePhoto={takePhoto} headingRef={headings.loss} />}
        {section === "why" && <WhySection headingRef={headings.why} onTour={() => tourStep(0)} />}
        {section === "samples" && <SamplesSection headingRef={headings.samples} />}
        {section === "phone" && <PhoneSection headingRef={headings.phone} />}
        {section === "plans" && <PlansSection headingRef={headings.plans} />}
        {section === "whatsapp" && <WhatsAppSection headingRef={headings.whatsapp} />}
        {section === "help" && <HelpSection stateName={place.state} district={place.district} headingRef={headings.help} />}
      </main>

      <footer className="mx-auto mt-16 w-full max-w-page px-4 md:px-6">
        <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-1 border-t border-rule py-4 text-[15px] leading-snug text-ink-soft">
          <p className="max-w-[62ch]">{t("footer")}</p>
          <a href="/classic/" className="inline-flex min-h-12 items-center underline decoration-1 underline-offset-4 hover:text-ink">
            {t("classic")}
          </a>
        </div>
      </footer>

      {/* Fixed at the bottom: "Get advice" stays under the thumb on Check crop (below 1024px), over the phone tab bar. */}
      <div ref={barRef} className="fixed inset-x-0 bottom-0 z-30">
        {section === "check" && (
          <div className="border-t border-rule bg-paper/95 px-4 pb-3 pt-3 backdrop-blur-sm md:pb-safe lg:hidden">
            {showSlip ? (
              <button type="button" className="btn btn-line w-full" onClick={reset}>
                <RotateCcw className="size-5" aria-hidden="true" />
                <span>{t("new_check")}</span>
              </button>
            ) : (
              <SubmitButton hintId="need-input-bar" ready={ready} busy={busy} onSubmit={submit} />
            )}
          </div>
        )}
        <TabBar {...nav} />
      </div>
    </div>
  );
}

function ErrorPanel({ t, code, onRetry, onPhoto }: { t: T; code: string; onRetry: () => void; onPhoto: () => void }) {
  const badImage = code === "bad_image";
  const message = code === "timeout" ? t("error_timeout") : badImage ? t("uncertain_title") : t("error_generic");
  return (
    <div role="alert" className="fade-in mt-5 rounded-md border border-l-4 border-rule border-l-laterite bg-card p-4 md:p-5">
      <div className="flex items-start gap-3">
        <TriangleAlert className="mt-0.5 size-6 shrink-0 text-laterite" aria-hidden="true" />
        <div className="min-w-0">
          <p className="t-h3">{message}</p>
          {badImage && <p className="mt-1 text-ink-soft">{t("photo_hint")}</p>}
        </div>
      </div>
      <div className="mt-4 flex flex-wrap gap-2 pl-9">
        {badImage ? (
          <button type="button" className="btn btn-primary" onClick={onPhoto}>
            <Camera className="size-5" aria-hidden="true" />
            <span>{t("photo_change")}</span>
          </button>
        ) : (
          <button type="button" className="btn btn-primary" onClick={onRetry}>
            <RotateCcw className="size-5" aria-hidden="true" />
            <span>{t("submit")}</span>
          </button>
        )}
      </div>
    </div>
  );
}
