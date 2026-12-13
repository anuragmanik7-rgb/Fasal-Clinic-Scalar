// "Ask": the voice-first front door (docs/VOICE_API.md). One big mic: tap, speak in your language, and the answer is
// spoken back with a small card for the price, the rain or the diagnosis. Each reply's context (crop, place, last
// question) goes back with the next turn, so a follow-up can be just "and wheat?". Typing always works too.
import { WhatsAppLine } from "./WhatsAppLine";
import { Camera, CloudHail, Languages, MapPin, Mic, Pause, RotateCcw, Send, Sprout, Square, Volume2 } from "lucide-react";
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type Ref } from "react";
import { fetchStormCheck, fetchWelcome, type DeviceFix, type DistressCard, type LossCard, type ResultData, type StormCheck, type VoiceCard, type VoiceContext, type VoiceIntent, type VoiceReply, type VoiceTurn } from "@/lib/api";
import { startBargeIn, type BargeIn } from "@/lib/bargein";
import type { Section } from "@/lib/route";
import { adviceSteps, isUncertain } from "@/lib/text";
import { scrollBehavior, useUi } from "@/lib/ui";
import { cn } from "@/lib/utils";
import { audioPlayer, sttMode, speakText, stopSpeaking, unlockAudio, useSpeechInput, useVoiceStatus } from "@/lib/voice";
import { PlaceField } from "./AdviceForm";
import { RowArrow, Working } from "./marks";
import { VoiceCardView } from "./VoiceCards";
import { DistressOverlay } from "./DistressOverlay";

/** Crops offered as chips when a reply needs one. */
const VOICE_CROPS = ["rice", "wheat", "maize", "cotton", "soybean", "tomato", "potato", "onion"] as const;
/** Said after a leaf or crop question: the photo is taken on the Crop check page. */
const TO_CHECK: Record<string, string> = {
  en: "Please upload a photo of the leaf. I am taking you to Crop check now.",
  hi: "कृपया पत्ती की फोटो अपलोड कीजिए। मैं आपको अभी फसल जाँच पर ले जा रहा हूँ।",
  hne: "पत्ता के फोटो अपलोड करव। मंय तुमन ल अभी फसल जाँच म ले जावत हंव।",
  mr: "कृपया पानाचा फोटो अपलोड करा. मी तुम्हाला आता पीक तपासणीवर नेत आहे.",
  bn: "পাতার একটি ছবি আপলোড করুন। আমি আপনাকে এখন ফসল পরীক্ষায় নিয়ে যাচ্ছি।",
  or: "ଦୟାକରି ପତ୍ରର ଫଟୋ ଅପଲୋଡ୍ କରନ୍ତୁ। ମୁଁ ଆପଣଙ୍କୁ ଏବେ ଫସଲ ଯାଞ୍ଚକୁ ନେଉଛି।",
  pa: "ਕਿਰਪਾ ਕਰਕੇ ਪੱਤੇ ਦੀ ਫੋਟੋ ਅਪਲੋਡ ਕਰੋ। ਮੈਂ ਤੁਹਾਨੂੰ ਹੁਣ ਫ਼ਸਲ ਜਾਂਚ ’ਤੇ ਲੈ ਜਾ ਰਿਹਾ ਹਾਂ।",
  gu: "કૃપા કરી પાનનો ફોટો અપલોડ કરો. હું તમને હવે પાક તપાસ પર લઈ જાઉં છું.",
  kn: "ದಯವಿಟ್ಟು ಎಲೆಯ ಫೋಟೋ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ. ನಾನು ನಿಮ್ಮನ್ನು ಈಗ ಬೆಳೆ ಪರೀಕ್ಷೆಗೆ ಕರೆದೊಯ್ಯುತ್ತಿದ್ದೇನೆ.",
  te: "దయచేసి ఆకు ఫోటో అప్‌లోడ్ చేయండి. నేను మిమ్మల్ని ఇప్పుడు పంట పరీక్షకు తీసుకెళ్తున్నాను.",
  ta: "இலையின் புகைப்படத்தை பதிவேற்றுங்கள். உங்களை இப்போது பயிர் பரிசோதனைக்கு அழைத்துச் செல்கிறேன்.",
};

const EXAMPLES = ["market", "rain", "water", "yellow", "photo", "help"] as const;
const GOTO_LABEL: Record<string, string> = {
  check: "nav_check",
  weather: "slip_weather_link",
  market: "slip_market_link",
  loss: "slip_loss_link",
  help: "voice_open_help",
};
const HISTORY_TURNS = 6;

type Where = { crop?: string | null; state?: string | null; district?: string | null };
type FarmerMsg = { id: number; role: "farmer"; text: string; photoUrl?: string };
type AssistantMsg = {
  id: number;
  role: "assistant";
  text: string;
  pending?: "voice" | "check";
  error?: boolean;
  audio?: string | null;
  card?: VoiceCard | null;
  need?: VoiceReply["need"];
  goto?: VoiceReply["goto"];
  intent?: VoiceIntent;
  where?: Where;
  /** seconds from the question to a spoken answer being ready (shown to the jury: voice latency) */
  secs?: number;
  /** what the farmer asked, to ask again once a missing crop, place or photo is given */
  asked?: string;
};
type Msg = FarmerMsg | AssistantMsg;

/** The Check crop run, as the Ask screen sees it when it sent a photo there. */
export interface CheckState {
  busy: boolean;
  /** the station working now, in words */
  stage: string | null;
  result: ResultData | null;
  error: string | null;
  /** counts finished runs (a result or an error) */
  seq: number;
}

/** A question (or a mic tap) handed over from another tab's "speak first" bar. */
export interface AskSeed {
  n: number;
  text?: string;
  listen?: boolean;
  /** the language the words were spoken in, when they came from another tab's mic */
  heardLang?: string;
  /** the words were spoken (not typed): keep the conversation hands-free */
  voice?: boolean;
  /** the voice start was tapped: speak the welcome, then listen hands-free */
  welcome?: boolean;
}

/** 72 hours from the latest storm event (a date or a time), in hours left; null without events. */
function hoursLeft(events: { date: string }[]): number | null {
  const times = events.map((e) => new Date(e.date.length <= 10 ? `${e.date}T18:00:00` : e.date).getTime()).filter((x) => !Number.isNaN(x));
  if (!times.length) return null;
  return (Math.max(...times) + 72 * 3600_000 - Date.now()) / 3600_000;
}

interface Props {
  active: boolean;
  headingRef: Ref<HTMLHeadingElement>;
  place: { state: string; district: string };
  onPlace: (state: string, district: string) => void;
  onFix: (f: DeviceFix) => void;
  /** px of fixed bars at the bottom of the screen (the phone tab bar), for the mic dock */
  dockOffset: number;
  check: CheckState;
  /** run the existing photo check with this photo and the farmer's words */
  onCheck: (photo: File, text: string) => void;
  onOpenCard: (card: VoiceCard, where: Where) => void;
  onGo: (s: Section) => void;
  seed?: AskSeed | null;
}

export function AskSection({ active, headingRef, place, onPlace, onFix, dockOffset, check, onCheck, onOpenCard, onGo, seed }: Props) {
  const { t, lang, meta, backend } = useUi();
  const mode = sttMode(useVoiceStatus(backend));
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [interim, setInterim] = useState("");
  const [thinking, setThinking] = useState(false);
  const [speaking, setSpeaking] = useState<number | null>(null);
  const [typed, setTyped] = useState("");
  const ctxRef = useRef<VoiceContext | null>(null);
  const idRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const meterRef = useRef<HTMLSpanElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const lastRef = useRef<HTMLLIElement>(null);
  const askedRef = useRef<HTMLLIElement>(null); // the farmer's latest question
  const awaitCheck = useRef<{ seq: number; id: number; loss?: boolean } | null>(null);
  const msgsRef = useRef(msgs);
  msgsRef.current = msgs;
  // hands-free: after every reply the mic opens again by itself, until Stop (or two silent tries)
  const [handsFree, setHandsFreeState] = useState(false);
  const handsFreeRef = useRef(false);
  const setHandsFree = (on: boolean) => {
    handsFreeRef.current = on;
    setHandsFreeState(on);
  };
  const repromptRef = useRef(0);
  const activeRef = useRef(active);
  activeRef.current = active;
  const bargeRef = useRef<BargeIn | null>(null);
  const micUsedRef = useRef(false);
  const lossWordsRef = useRef<string | null>(null);
  // the distress screen (a reply with a "distress" card), and whether its dialer is about to open
  const [distress, setDistress] = useState<{ id: number; data: DistressCard; text: string } | null>(null);
  const [dialing, setDialing] = useState(false);
  const dialTimer = useRef(0);
  const distressRef = useRef(distress);
  distressRef.current = distress;
  // hail / heavy rain / strong wind at the farmer's place in the last days
  const [storm, setStorm] = useState<StormCheck | null>(null);
  const stormAsk = useRef<Promise<StormCheck | null> | null>(null);
  const stormSaid = useRef(false);

  /* ── speaking a reply ─────────────────────────────────────────────── */
  const listenAgain = useRef<() => void>(() => {});
  const interruptRef = useRef<() => void>(() => {});
  const stopBarge = () => {
    bargeRef.current?.stop();
    bargeRef.current = null;
  };
  const play = useCallback(
    (m: AssistantMsg, after?: () => void, onBlocked?: () => void) => {
      stopSpeaking();
      stopBarge();
      setSpeaking(m.id);
      let ended = false;
      // never talk over the farmer: while the reply plays, a voice on the mic stops it (once the mic is in use)
      if (handsFreeRef.current || micUsedRef.current) bargeRef.current = startBargeIn(() => interruptRef.current());
      const finish = (listen: boolean) => {
        if (ended) return;
        ended = true;
        stopBarge();
        setSpeaking((cur) => (cur === m.id ? null : cur));
        if (!listen) return;
        if (after) return after();
        if (m.card?.type === "distress") return; // the call screen takes over
        const isLast = msgsRef.current.at(-1)?.id === m.id;
        if (!isLast || !activeRef.current) return;
        if (m.need === "photo" && m.intent !== "loss") {
          window.setTimeout(() => {
            if (msgsRef.current.at(-1)?.id === m.id && location.hash.startsWith("#/ask")) location.hash = "#/check";
          }, 900);
          return;
        }
        // hands-free: listen again after every answer; otherwise only when the reply asked for a crop or a place
        if ((handsFreeRef.current && m.need !== "photo") || m.need === "crop" || m.need === "place") listenAgain.current();
      };
      const done = () => finish(true);
      const fallback = () => {
        if (!ended) speakText(m.text, lang, done);
      };
      if (m.audio) {
        const a = audioPlayer();
        a.onended = done;
        a.onpause = () => !a.ended && a.currentTime > 0 && finish(false); // stopped by the farmer
        a.onerror = fallback;
        a.src = m.audio;
        a.play().catch((e: unknown) => {
          // the browser won't play sound before the first tap (autoplay rule): don't wait on a voice
          // that can't speak, listen straight away; the words are on screen
          if (onBlocked && (e as { name?: string })?.name === "NotAllowedError") {
            ended = true;
            stopBarge();
            setSpeaking((cur) => (cur === m.id ? null : cur));
            onBlocked();
          } else fallback();
        });
      } else speakText(m.text, lang, done);
    },
    [lang],
  );
  const silence = () => {
    stopBarge();
    stopSpeaking();
    setSpeaking(null);
  };

  /* ── one turn ─────────────────────────────────────────────────────── */
  const history = (): VoiceTurn[] =>
    msgsRef.current
      .filter((m) => m.text && !(m.role === "assistant" && (m.pending || m.error)))
      .slice(-HISTORY_TURNS)
      .map((m) => ({ role: m.role, content: m.text }));

  const ask = async (shown: string, opts?: { send?: string; context?: Partial<VoiceContext>; heardLang?: string }) => {
    const text = (opts?.send ?? shown).trim();
    if (!text) return;
    silence();
    speech.clearError();
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    const turns = history();
    const fid = ++idRef.current;
    const aid = ++idRef.current;
    setMsgs((ms) => [...ms, { id: fid, role: "farmer", text: shown.trim() }, { id: aid, role: "assistant", text: "", pending: "voice" }]);
    setThinking(true);
    const context = opts?.context ? { ...(ctxRef.current ?? {}), ...opts.context } : ctxRef.current;
    let msg: AssistantMsg;
    const t0 = performance.now();
    try {
      const r = await backend.voice(
        { text, lang, heard_lang: opts?.heardLang, state: place.state || undefined, district: place.district || undefined, context, history: turns },
        ctrl.signal,
      );
      if (ctrl.signal.aborted) return;
      ctxRef.current = r.context ?? context;
      const slot = (k: string) => (r.context?.[k] as string | null | undefined) ?? r.slots?.[k] ?? null;
      // a place said out loud is remembered when the farmer had not picked one yet
      const st = slot("state");
      if (!place.state && st && meta.states[st]) {
        const di = slot("district");
        onPlace(st, di && meta.states[st].includes(di) ? di : meta.states[st][0]);
      }
      repromptRef.current = 0;
      msg = {
        id: aid,
        role: "assistant",
        text: r.reply,
        audio: r.audio,
        card: r.card,
        need: r.need,
        goto: r.goto,
        intent: r.intent,
        where: { crop: slot("crop"), state: slot("state") ?? place.state, district: slot("district") ?? place.district },
        asked: text,
        secs: Math.round((performance.now() - t0) / 100) / 10,
      };
    } catch {
      if (ctrl.signal.aborted) return;
      msg = { id: aid, role: "assistant", text: t("error_generic"), error: true, asked: text };
    }
    setMsgs((ms) => ms.map((m) => (m.id === aid ? msg : m)));
    setThinking(false);
    if (msg.card?.type === "distress") {
      openDistress(msg, msg.card.data);
      return;
    }
    if (msg.need === "photo" && msg.intent !== "loss") msg = { ...msg, text: `${msg.text}\n\n${TO_CHECK[lang] || TO_CHECK.en}` };
    setMsgs((ms) => ms.map((m) => (m.id === aid ? msg : m)));
    play(msg);
    if (msg.need === "photo" && msg.intent !== "loss") {
      // leaf or crop question: give the reply time to be heard, then open Crop check for the photo
      const id = msg.id;
      const wait = Math.min(14000, Math.max(5000, msg.text.length * 55));
      window.setTimeout(() => {
        if (msgsRef.current.at(-1)?.id === id && location.hash.startsWith("#/ask")) location.hash = "#/check";
      }, wait);
    }
    if (msg.need === "photo" && msg.intent === "loss") fileRef.current?.click(); // opens only while the tap still counts; the button stays
  };

  /* ── the safety net: a calm call screen, then the phone's dialer ───── */
  const dial = (id: number, tel: string) => {
    window.clearTimeout(dialTimer.current);
    if (distressRef.current?.id !== id) return; // the farmer went back
    setDialing(true);
    window.setTimeout(() => {
      if (distressRef.current?.id === id) window.location.href = tel;
    }, 600);
  };
  const openDistress = (msg: AssistantMsg, data: DistressCard) => {
    speech.cancel();
    const tel = data.primary_tel || data.numbers?.[0]?.tel || "tel:14416";
    setDialing(false);
    setDistress({ id: msg.id, data, text: msg.text });
    distressRef.current = { id: msg.id, data, text: msg.text };
    play(msg, () => dial(msg.id, tel));
    if (!msg.audio) dialTimer.current = window.setTimeout(() => dial(msg.id, tel), 5000);
  };
  const closeDistress = () => {
    window.clearTimeout(dialTimer.current);
    setDistress(null);
    distressRef.current = null;
    setDialing(false);
    silence();
  };

  /* ── the mic ──────────────────────────────────────────────────────── */
  const speech = useSpeechInput({
    lang,
    backend,
    mode,
    meterRef,
    onInterim: setInterim,
    onText: (s, heard) => {
      setInterim("");
      repromptRef.current = 0;
      void ask(s, { heardLang: heard });
    },
    onNothing: () => {
      if (!handsFreeRef.current || !activeRef.current || distressRef.current) return;
      if (repromptRef.current < 1) {
        // one gentle re-prompt, then listen once more
        repromptRef.current++;
        speakText(t("hf_reprompt"), lang, () => window.setTimeout(() => listenAgain.current(), 150));
      } else {
        repromptRef.current = 0;
        setHandsFree(false); // two silences: pause; the mic is one tap away
      }
    },
  });
  listenAgain.current = () => {
    if (distressRef.current || !activeRef.current) return;
    if (mode && mode !== "none" && speech.phase === "idle") {
      micUsedRef.current = true;
      speech.start(true);
    }
  };
  // the farmer started talking over a reply (or tapped it): stop the reply and listen
  interruptRef.current = () => {
    stopBarge();
    stopSpeaking();
    setSpeaking(null);
    window.setTimeout(() => listenAgain.current(), 60);
  };
  const listening = speech.phase === "listening";
  const working = speech.phase === "busy" || thinking;
  const onMic = () => {
    unlockAudio(); // inside the tap, so the reply may play out loud later
    if (listening) return speech.stop();
    if (speaking != null) silence();
    if (working) return;
    setInterim("");
    micUsedRef.current = true;
    repromptRef.current = 0;
    setHandsFree(true); // voice-first: once the farmer speaks, the conversation stays hands-free
    speech.start();
  };
  const stopHandsFree = () => {
    setHandsFree(false);
    speech.cancel();
    silence();
  };

  /* ── the spoken welcome (from the voice start), then a storm notice, then listening ── */
  const loadStorm = useCallback(() => {
    if (!place.state || !place.district) return null;
    const p = fetchStormCheck(place.state, place.district, lang);
    stormAsk.current = p;
    void p.then((r) => {
      if (stormAsk.current === p) setStorm(r && r.notice ? r : null);
    });
    return p;
  }, [place.state, place.district, lang]);
  useEffect(() => {
    stormSaid.current = false;
    loadStorm();
  }, [loadStorm]);

  const stormCard = (r: StormCheck): VoiceCard => {
    const data: LossCard = { events: r.events, hours_left: hoursLeft(r.events), deadline: null, helpline: "14447", steps: [], claim: null, place: place.district || null };
    return { type: "loss", data };
  };
  const sayStorm = async (then: () => void) => {
    const p = stormAsk.current;
    const r = p ? await Promise.race([p, new Promise<null>((res) => window.setTimeout(() => res(null), 3000))]) : null;
    if (!r?.notice || stormSaid.current) return then();
    stormSaid.current = true;
    const nid = ++idRef.current;
    const m: AssistantMsg = { id: nid, role: "assistant", text: r.notice, audio: r.audio, card: stormCard(r), intent: "loss" };
    setMsgs((ms) => [...ms, m]);
    play(m, then);
  };
  const welcome = async () => {
    silence();
    speech.cancel();
    micUsedRef.current = true;
    repromptRef.current = 0;
    setHandsFree(true);
    const wid = ++idRef.current;
    setMsgs((ms) => [...ms, { id: wid, role: "assistant", text: "", pending: "voice" }]);
    const w = await fetchWelcome(lang);
    const m: AssistantMsg = { id: wid, role: "assistant", text: w?.text || t("vs_welcome"), audio: w?.audio ?? null, intent: "chat" };
    setMsgs((ms) => ms.map((x) => (x.id === wid ? m : x)));
    play(m, () => void sayStorm(() => listenAgain.current()), () => listenAgain.current());
  };
  // a question or mic tap handed over from another tab
  const seedN = seed?.n;
  useEffect(() => {
    if (!seed) return;
    if (seed.welcome) void welcome();
    else if (seed.text) {
      if (seed.voice) {
        micUsedRef.current = true;
        repromptRef.current = 0;
        setHandsFree(true); // spoken on another tab: after the reply, listen again here
      }
      void ask(seed.text, { heardLang: seed.heardLang });
    }
    else if (seed.listen && !listening && !working) {
      if (speaking != null) silence();
      setInterim("");
      speech.start();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only a new hand-over triggers this
  }, [seedN]);
  // leaving the tab stops listening (the reply may finish speaking)
  const cancelListening = speech.cancel;
  useEffect(() => {
    if (!active) cancelListening();
  }, [active, cancelListening]);
  useEffect(() => () => {
    abortRef.current?.abort();
    bargeRef.current?.stop();
    window.clearTimeout(dialTimer.current);
    stopSpeaking();
  }, []);

  /* ── a photo for the check, when a reply asked for one ────────────── */
  const pickPhoto = () => {
    lossWordsRef.current = null;
    fileRef.current?.click();
  };
  const pickLossPhoto = () => {
    lossWordsRef.current = t("ls_photo_words");
    silence();
    fileRef.current?.click();
  };
  const onPhoto = (f: File) => {
    silence();
    const asked =
      lossWordsRef.current ?? [...msgsRef.current].reverse().find((m): m is AssistantMsg => m.role === "assistant" && m.need === "photo")?.asked ?? "";
    const fid = ++idRef.current;
    const aid = ++idRef.current;
    setMsgs((ms) => [...ms, { id: fid, role: "farmer", text: asked, photoUrl: URL.createObjectURL(f) }, { id: aid, role: "assistant", text: "", pending: "check" }]);
    awaitCheck.current = { seq: check.seq, id: aid, loss: !!lossWordsRef.current };
    lossWordsRef.current = null;
    onCheck(f, asked);
  };
  useEffect(() => {
    const w = awaitCheck.current;
    if (!w || check.seq <= w.seq) return;
    awaitCheck.current = null;
    let msg: AssistantMsg;
    if (check.result) {
      const r = check.result;
      if (r.diagnosis?.invalid_image) {
        // not a leaf (a selfie, a document...): say so plainly and ask for a leaf photo
        msg = { id: w.id, role: "assistant", text: r.treatment || t("uncertain_title"), audio: r.audio_url, need: "photo", intent: "photo" };
      } else {
        const name = !isUncertain(r) && r.diagnosis ? r.diagnosis.name : t("uncertain_title");
        const first = adviceSteps(r)[0];
        const stop = ["hi", "hne", "mr", "bn", "or", "pa"].includes(lang) ? "।" : ".";
        msg = { id: w.id, role: "assistant", text: first ? `${name}${stop} ${first}` : name, audio: r.audio_url, card: { type: "diagnose", data: r }, intent: "photo", goto: w.loss ? "loss" : undefined };
      }
    } else {
      const code = check.error;
      msg = { id: w.id, role: "assistant", error: true, text: code === "timeout" ? t("error_timeout") : code === "bad_image" ? t("uncertain_title") : t("error_generic") };
    }
    setMsgs((ms) => ms.map((m) => (m.id === w.id ? msg : m)));
    play(msg);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- a finished run is the only trigger
  }, [check.seq]);

  /* ── keep the newest exchange in view: the question at the top when its reply lands ── */
  const last = msgs.at(-1);
  const lastKey = last ? `${last.id}:${last.role === "assistant" && !!last.pending}` : "";
  useLayoutEffect(() => {
    if (!active || !last) return;
    const landed = last.role === "assistant" && !last.pending;
    const el = landed ? (askedRef.current ?? lastRef.current) : lastRef.current;
    el?.scrollIntoView({ behavior: scrollBehavior(), block: landed ? "start" : "nearest" });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when a message is added or a reply lands
  }, [lastKey]);

  const restart = () => {
    abortRef.current?.abort();
    speech.cancel();
    silence();
    setHandsFree(false);
    awaitCheck.current = null;
    ctxRef.current = null;
    setThinking(false);
    setInterim("");
    setMsgs([]);
  };

  /* ── status line ──────────────────────────────────────────────────── */
  const err = speech.error;
  const status = listening
    ? t("voice_listening")
    : working
      ? t("voice_thinking")
      : speaking != null
        ? t("voice_speaking")
        : handsFree && err === "nothing"
          ? t("hf_reprompt")
          : err === "no_key"
          ? t("voice_no_key")
          : err === "blocked"
            ? t("voice_mic_blocked")
            : err === "nothing"
              ? t("voice_heard_nothing")
              : err === "failed"
                ? t("transcribe_failed")
                : t("mic_start");
  const pausedHint = !handsFree && micUsedRef.current && !listening && !working && speaking == null ? t("hf_paused") : "";
  const hint = listening ? t("mic_stop") : speaking != null ? (handsFree ? t("hf_tap_interrupt") : t("voice_tap_to_talk")) : pausedHint;
  const noVoice = mode === "none";
  const empty = msgs.length === 0;
  // the farmer has asked something: switch from the full-width mic to the conversation
  const started = msgs.some((m) => m.role === "farmer");
  const lastId = msgs.at(-1)?.id;
  const askedId = [...msgs].reverse().find((m) => m.role === "farmer")?.id;

  const micButton = (big: boolean) => (
    <button
      type="button"
      onClick={onMic}
      disabled={working && !listening}
      aria-pressed={listening}
      aria-label={listening ? t("mic_stop") : t("mic_start")}
      aria-describedby="ask-status"
      className={cn(
        "mic relative grid shrink-0 place-items-center rounded-full bg-haldi text-haldi-ink transition-transform active:scale-95 disabled:cursor-progress",
        big ? "size-36" : "size-[72px]",
        listening && "mic-on",
        listening && mode === "browser" && "mic-pulse",
      )}
    >
      <span ref={meterRef} aria-hidden="true" className="mic-ring pointer-events-none absolute inset-0 rounded-full" />
      <span className="relative">
        {listening ? (
          <Square className={cn("fill-current", big ? "size-10" : "size-7")} aria-hidden="true" />
        ) : working ? (
          <Working className={big ? "size-12" : "size-8"} />
        ) : speaking != null ? (
          <Volume2 className={big ? "size-14" : "size-9"} aria-hidden="true" />
        ) : (
          <Mic className={big ? "size-14" : "size-9"} aria-hidden="true" />
        )}
      </span>
    </button>
  );

  // the question box (for Wispr Flow dictation or typing): under the big mic on the first screen,
  // in the side column once a conversation has started
  const typeForm = (
    <form
      className="w-full text-left"
      onSubmit={(e) => {
        e.preventDefault();
        const s = typed.trim();
        if (!s || thinking) return;
        unlockAudio();
        setTyped("");
        void ask(s);
      }}
    >
      <label htmlFor="ask-text" className="t-label mb-2 block">
        {t("voice_type_label")}
      </label>
      <div className="flex gap-2">
        <input
          id="ask-text"
          type="text"
          lang={lang}
          enterKeyHint="send"
          autoComplete="off"
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          placeholder={t("voice_type_placeholder")}
          className="field min-w-0 flex-1"
        />
        <button type="submit" className="btn btn-line shrink-0 px-4" disabled={!typed.trim() || thinking}>
          <Send className="size-5" aria-hidden="true" />
          <span>{t("voice_send")}</span>
        </button>
      </div>
      <p className="t-label mt-2 font-normal text-ink-soft">{t("wispr_hint")}</p>
    </form>
  );

  return (
    <section aria-labelledby="sec-ask" className="pt-4 lg:pt-6">
      {/* the first view: one full-width mic, voice first */}
      {!started && (
        <div className="flex min-h-[calc(100dvh-11rem)] flex-col items-center justify-center rounded-lg border-2 border-haldi/50 bg-card px-4 py-8 text-center md:px-10 lg:py-12">
          <p className="t-label mb-2 font-semibold uppercase tracking-wide text-haldi">{t("ak_kicker")}</p>
          <h1 id="sec-ask" ref={headingRef} tabIndex={-1} className="t-display focus-quiet max-w-[22ch]">
            {t("ak_title")}
          </h1>
          <p className="mt-3 max-w-[58ch] text-[19px] leading-snug text-ink-soft">{t("ak_lead")}</p>
          {noVoice ? (
            <p className="mt-6 flex items-start gap-3 rounded-md border border-dashed border-rule bg-paper px-4 py-4 text-left">
              <Mic className="mt-0.5 size-5 shrink-0 text-ink-soft" aria-hidden="true" />
              <span className="min-w-0">{t("voice_no_key")}</span>
            </p>
          ) : (
            <div className="mt-7 flex flex-col items-center gap-3">
              {micButton(true)}
              <p id="ask-status" className="t-h3 mt-2 min-h-[1.3em] max-w-[30ch]" aria-live="polite">
                {status}
              </p>
              {hint && <p className="-mt-2 text-[15px] text-ink-soft">{hint}</p>}
              {interim && (
                <p className="max-w-[36ch] text-[19px] italic leading-snug text-ink" lang={lang}>
                  “{interim}”
                </p>
              )}
            </div>
          )}
          <p className="mt-5 max-w-[46ch] font-semibold text-green-ink">{t("ak_why")}</p>
          <WhatsAppLine className="mt-4 max-w-xl" />
          <div className="w-full max-w-2xl text-left">
            {storm?.notice && (
              <button
                type="button"
                onClick={() => {
                  unlockAudio();
                  pickLossPhoto();
                }}
                className="fade-in mt-4 flex w-full items-start gap-3 rounded-md border border-l-4 border-rule border-l-laterite bg-card px-4 py-3 text-left"
              >
                <CloudHail className="mt-0.5 size-6 shrink-0 text-laterite" aria-hidden="true" />
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold leading-snug" lang={lang}>
                    {storm.notice}
                  </span>
                  <span className="mt-1 inline-flex items-center gap-1 text-[15px] font-semibold text-laterite underline decoration-1 underline-offset-4">
                    {t("storm_cta")}
                  </span>
                </span>
              </button>
            )}

          </div>
          {!empty && (
            <ol role="log" aria-label={t("ak_title")} className="mt-6 flex w-full max-w-2xl flex-col gap-4 text-left">
              {msgs.map((m) => (
                <li key={m.id} ref={m.id === lastId ? lastRef : undefined}>
                  {m.role === "assistant" && (
                    <AssistantBubble
                      m={m}
                      last={m.id === lastId}
                      speaking={speaking === m.id}
                      check={check}
                      onReplay={() => (speaking === m.id ? silence() : play(m))}
                      onCrop={() => {}}
                      place={place}
                      onPlace={onPlace}
                      onFix={onFix}
                      onPlaceGo={() => {}}
                      onPhoto={pickPhoto}
                      onLossPhoto={pickLossPhoto}
                      onInterrupt={speaking === m.id ? () => interruptRef.current() : undefined}
                      onOpenCard={onOpenCard}
                      onGo={onGo}
                    />
                  )}
                </li>
              ))}
            </ol>
          )}
          <p className="mt-6 text-[15px] text-ink-soft">{t("ak_more")}</p>
        </div>
      )}

      {/* in a conversation: the exchange, with the mic docked at the bottom */}
      {started && (
        <div className="mx-auto w-full max-w-3xl">
          <h1 id="sec-ask" ref={headingRef} tabIndex={-1} className="t-h2 focus-quiet">
            {t("ak_title")}
          </h1>
        {storm?.notice && (
          <button
            type="button"
            onClick={() => {
              unlockAudio();
              pickLossPhoto();
            }}
            className="fade-in mt-4 flex w-full items-start gap-3 rounded-md border border-l-4 border-rule border-l-laterite bg-card px-4 py-3 text-left"
          >
            <CloudHail className="mt-0.5 size-6 shrink-0 text-laterite" aria-hidden="true" />
            <span className="min-w-0 flex-1">
              <span className="block font-semibold leading-snug" lang={lang}>
                {storm.notice}
              </span>
              <span className="mt-1 inline-flex items-center gap-1 text-[15px] font-semibold text-laterite underline decoration-1 underline-offset-4">
                {t("storm_cta")}
              </span>
            </span>
          </button>
        )}

        {!empty && (
          <ol role="log" aria-label={t("ask_title")} className="mt-6 flex flex-col gap-4">
            {msgs.map((m) => (
              <li key={m.id} ref={m.id === lastId ? lastRef : m.id === askedId ? askedRef : undefined} className="scroll-mb-40 scroll-mt-4">
                {m.role === "farmer" ? (
                  <FarmerBubble m={m} />
                ) : (
                  <AssistantBubble
                    m={m}
                    last={m.id === lastId}
                    speaking={speaking === m.id}
                    check={check}
                    onReplay={() => (speaking === m.id ? silence() : play(m))}
                    onCrop={(c) => {
                      unlockAudio();
                      void ask(t(`crop_${c}`), { send: `${m.asked ?? ""} ${t(`crop_${c}`)}`.trim(), context: { crop: c } });
                    }}
                    place={place}
                    onPlace={onPlace}
                    onFix={onFix}
                    onPlaceGo={() => {
                      unlockAudio();
                      void ask(`${place.district}, ${place.state}`, { send: m.asked ?? "", context: { state: place.state, district: place.district } });
                    }}
                    onPhoto={pickPhoto}
                    onLossPhoto={pickLossPhoto}
                    onInterrupt={speaking === m.id ? () => interruptRef.current() : undefined}
                    onOpenCard={onOpenCard}
                    onGo={onGo}
                  />
                )}
              </li>
            ))}
            {listening && interim && (
              <li className="ml-auto max-w-[85%] rounded-2xl rounded-br-sm border border-dashed border-ink/40 px-4 py-2.5 text-ink-soft" lang={lang}>
                {interim}
              </li>
            )}
          </ol>
        )}

        {/* in a conversation: the mic docks at the bottom of the screen, above the tab bar */}
        {started && !noVoice && (
          <div className="sticky z-20 -mx-4 mt-5 border-t border-rule bg-paper/95 px-4 py-3 backdrop-blur-sm md:mx-0 md:rounded-md md:border md:bg-card/95" style={{ bottom: dockOffset }}>
            <div className="flex items-center gap-4">
              {micButton(false)}
              <div className="min-w-0 flex-1">
                <p id="ask-status" className="t-h3 flex items-center gap-2" aria-live="polite">
                  {speaking != null && (
                    <span className="speak-bars inline-flex h-[18px] items-center text-haldi" aria-hidden="true">
                      <span />
                      <span />
                      <span />
                    </span>
                  )}
                  <span className="min-w-0">{status}</span>
                </p>
                {hint && <p className="text-[15px] leading-snug text-ink-soft">{hint}</p>}
                {handsFree && !hint && <p className="text-[13px] leading-snug text-ink-soft">{t("hf_on")}</p>}
              </div>
              {handsFree && (
                <button type="button" className="btn btn-line shrink-0 px-3" onClick={stopHandsFree} aria-label={t("hf_stop")}>
                  <Pause className="size-5" aria-hidden="true" />
                  <span className="hidden sm:inline">{t("hf_stop")}</span>
                </button>
              )}
            </div>
          </div>
        )}
        </div>
      )}

      {/* below the mic: questions to try (3 × 2), then typing as the fallback */}
      <div className="mx-auto mt-10 flex w-full max-w-page flex-col gap-8">
        <fieldset>
          <legend className="t-h3 mb-3">{t("voice_try")}</legend>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {EXAMPLES.map((k) => (
              <button
                key={k}
                type="button"
                className="flex min-h-16 items-center rounded-md border border-rule bg-card px-4 py-3 text-left text-[17px] font-semibold leading-snug transition-colors hover:border-haldi disabled:opacity-60"
                disabled={thinking}
                onClick={() => {
                  unlockAudio();
                  void ask(t(`voice_ex_${k}`));
                }}
              >
                {t(`voice_ex_${k}`)}
              </button>
            ))}
          </div>
        </fieldset>

        <div className="max-w-xl">{typeForm}</div>

        {started && (
          <button type="button" className="btn btn-quiet self-start" onClick={restart}>
            <RotateCcw className="size-5" aria-hidden="true" />
            <span>{t("voice_new")}</span>
          </button>
        )}

          {!started && (
            <div className="flex flex-col gap-4">
              <ul className="flex flex-col gap-3">
                {([
                  [Languages, "ask_p1_t", "ask_p1_b"],
                  [Volume2, "ask_p2_t", "ask_p2_b"],
                  [Sprout, "ask_p3_t", "ask_p3_b"],
                ] as const).map(([Icon, title, body]) => (
                  <li key={title} className="flex items-start gap-3 rounded-md border border-rule bg-card p-3">
                    <span className="grid size-10 shrink-0 place-items-center rounded-full bg-haldi/20 text-haldi">
                      <Icon className="size-5" aria-hidden="true" />
                    </span>
                    <span className="min-w-0">
                      <span className="block font-semibold leading-snug">{t(title)}</span>
                      <span className="block text-[15px] leading-snug text-ink-soft">{t(body)}</span>
                    </span>
                  </li>
                ))}
              </ul>
              {meta?.languages && (
                <div>
                  <p className="t-label mb-2">{t("ask_langs_label")}</p>
                  <ul className="flex flex-wrap gap-x-3 gap-y-1 text-[17px] font-medium text-ink">
                    {meta.languages.map((l) => (
                      <li key={l.code} lang={l.code === "hne" ? "hi" : l.code}>
                        {l.native}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
      </div>

      {distress && <DistressOverlay data={distress.data} text={distress.text} dialing={dialing} onBack={closeDistress} />}

      {/* camera on phones, file picker elsewhere */}
      <input
        ref={fileRef}
        type="file"
        accept="image/*"
        capture="environment"
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) onPhoto(f);
          e.target.value = "";
        }}
      />
    </section>
  );
}

/* ── bubbles ────────────────────────────────────────────────────────── */
function FarmerBubble({ m }: { m: FarmerMsg }) {
  const { t, lang } = useUi();
  return (
    <div className="fade-in ml-auto w-fit max-w-[85%] overflow-hidden rounded-2xl rounded-br-sm bg-ink text-paper">
      {m.photoUrl && <img src={m.photoUrl} alt={t("photo_label")} className="aspect-[4/3] w-56 max-w-full object-cover" />}
      {m.text && (
        <p className="px-4 py-2.5 text-[17px] leading-snug" lang={lang}>
          <span className="sr-only">{t("voice_you")}: </span>
          {m.text}
        </p>
      )}
    </div>
  );
}

function AssistantBubble(props: {
  m: AssistantMsg;
  last: boolean;
  speaking: boolean;
  check: CheckState;
  onReplay: () => void;
  onCrop: (c: string) => void;
  place: { state: string; district: string };
  onPlace: (state: string, district: string) => void;
  onFix: (f: DeviceFix) => void;
  onPlaceGo: () => void;
  onPhoto: () => void;
  onLossPhoto: () => void;
  /** set while this reply is speaking: a tap on it stops the reply and listens */
  onInterrupt?: () => void;
  onOpenCard: (card: VoiceCard, where: Where) => void;
  onGo: (s: Section) => void;
}) {
  const { m, last, speaking, check } = props;
  const { t, lang } = useUi();
  if (m.pending) {
    return (
      <div className="w-fit max-w-full rounded-2xl rounded-bl-sm border border-rule bg-card px-4 py-3" aria-busy="true">
        <p className="flex items-center gap-3 text-ink-soft">
          <Working />
          <span>{m.pending === "check" ? (check.stage ?? t("submitting")) : t("voice_thinking")}</span>
        </p>
      </div>
    );
  }
  const cardIsGoto = m.card && (m.goto === m.card.type || (m.goto === "weather" && m.card.type === "water") || (m.goto === "help" && m.card.type === "helpline") || (m.goto === "check" && m.card.type === "diagnose"));
  return (
    <div className={cn("fade-in max-w-full rounded-2xl rounded-bl-sm border bg-card px-4 py-3", m.error ? "border-laterite/60" : speaking ? "border-haldi" : "border-rule")}>
      <div className="flex items-start gap-3">
        <p
          className={cn("min-w-0 flex-1 pt-1 text-[19px] font-medium leading-snug", props.onInterrupt && "cursor-pointer")}
          lang={lang}
          onClick={props.onInterrupt}
        >
          <span className="sr-only">{t("brand")}: </span>
          {m.text}
        </p>
        <button
          type="button"
          className="btn btn-quiet -mr-2 -mt-1 shrink-0 px-2.5"
          onClick={props.onReplay}
          aria-pressed={speaking}
          aria-label={speaking ? t("voice_stop_audio") : t("voice_replay")}
          title={speaking ? t("voice_stop_audio") : t("voice_replay")}
        >
          {speaking ? <Square className="size-5 fill-current" aria-hidden="true" /> : <Volume2 className="size-6" aria-hidden="true" />}
        </button>
      </div>

      {m.secs != null && (
        <p className="mt-1 text-[13px] tabular-nums text-ink-soft" aria-label={`${m.secs} s`}>
          ⏱ {m.secs.toFixed(1)} s
        </p>
      )}

      {m.card && <VoiceCardView card={m.card} where={m.where ?? {}} intent={m.intent} onOpen={props.onOpenCard} onLossPhoto={props.onLossPhoto} />}

      {last && m.need === "crop" && (
        <fieldset className="mt-3">
          <legend className="t-label mb-2">{t("voice_pick_crop")}</legend>
          <div className="flex flex-wrap gap-2">
            {VOICE_CROPS.map((c) => (
              <button key={c} type="button" className="chip" onClick={() => props.onCrop(c)}>
                {t(`crop_${c}`)}
              </button>
            ))}
          </div>
        </fieldset>
      )}

      {last && m.need === "place" && (
        <div className="mt-3 rounded-md border border-rule bg-paper/60 px-4 py-4">
          <p className="t-h3 mb-3 flex items-center gap-2">
            <MapPin className="size-5 shrink-0 text-ink-soft" aria-hidden="true" />
            {t("voice_pick_place")}
          </p>
          <PlaceField idPrefix="ask-" stateName={props.place.state} district={props.place.district} onPlace={props.onPlace} onFix={props.onFix} />
          <button type="button" className="btn btn-primary mt-4 w-full" disabled={!props.place.state || !props.place.district} onClick={props.onPlaceGo}>
            <span>{t("voice_continue")}</span>
            <RowArrow />
          </button>
        </div>
      )}

      {last && m.need === "photo" && (
        <button type="button" className="btn btn-primary mt-3 w-full min-h-14 text-[19px]" onClick={props.onPhoto}>
          <Camera className="size-6" aria-hidden="true" />
          <span>{t("photo_cta")}</span>
        </button>
      )}
      {last && m.need === "photo" && m.intent !== "loss" && (
        <p className="mt-2 text-[15px] leading-snug text-ink-soft">{t("leaf_crops")}</p>
      )}

      {m.goto && !cardIsGoto && GOTO_LABEL[m.goto] && (
        <button type="button" className="btn btn-line mt-3 w-full justify-between text-left sm:w-auto" onClick={() => props.onGo(m.goto as Section)}>
          <span>{t(GOTO_LABEL[m.goto])}</span>
          <RowArrow />
        </button>
      )}
    </div>
  );
}
