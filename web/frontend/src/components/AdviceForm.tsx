import * as SwitchPrimitive from "@radix-ui/react-switch";
import { ChevronDown, MapPin, Mic, Square } from "lucide-react";
import { useRef, useState, type ReactNode } from "react";
import type { DeviceFix } from "@/lib/api";
import { numberFmt } from "@/lib/text";
import { cn } from "@/lib/utils";
import { useUi } from "@/lib/ui";
import { sttMode, useSpeechInput, useVoiceStatus } from "@/lib/voice";
import { Working } from "./marks";

const CHIPS = ["spots", "yellow", "pests", "fungus", "wilt", "healthy"] as const;

/* ── What do you see? + mic ─────────────────────────────────────────── */
// The mic uses the same speech path as the Ask screen (lib/voice.ts): server transcription when it is set up,
// else the browser's recogniser (its words appear live in the box), and it stops by itself after a pause.
export function DescribeField({ text, onText }: { text: string; onText: (s: string) => void }) {
  const { t, lang, backend } = useUi();
  const mode = sttMode(useVoiceStatus(backend));
  const base = useRef(""); // what the box held when the farmer started speaking
  const join = (said: string) => (base.current ? `${base.current} ${said}` : said);
  const speech = useSpeechInput({ lang, backend, mode, onText: (s) => onText(join(s)), onInterim: (s) => onText(join(s)) });
  const mic = speech.error === "no_key" ? "no_key" : speech.error && speech.error !== "nothing" ? "failed" : speech.phase === "listening" ? "recording" : speech.phase;
  const start = () => {
    base.current = text.trim();
    speech.start();
  };
  const stop = speech.stop;
  const showMic = mode != null; // "none" still shows the button: a tap explains that voice is not set up

  return (
    <div>
      <label htmlFor="describe" className="t-label mb-2 block">
        {t("describe_label")}
      </label>
      <textarea
        id="describe"
        rows={3}
        value={text}
        onChange={(e) => onText(e.target.value)}
        placeholder={t("describe_placeholder")}
        className="field block min-h-[104px] resize-y"
      />
      {showMic && (
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
          {mic !== "no_key" && (
            <button
              type="button"
              className="btn btn-primary"
              onClick={mic === "recording" ? stop : start}
              disabled={mic === "busy"}
              aria-pressed={mic === "recording"}
            >
              {mic === "recording" ? (
                <>
                  <Square className="size-4 fill-current" aria-hidden="true" />
                  <span>{t("speak_stop")}</span>
                  <span className="rec-dot size-2.5 rounded-full bg-haldi" aria-hidden="true" />
                </>
              ) : mic === "busy" ? (
                <>
                  <Working />
                  <span>{t("speak")}</span>
                </>
              ) : (
                <>
                  <Mic className="size-5" aria-hidden="true" />
                  <span>{t("speak")}</span>
                </>
              )}
            </button>
          )}
          <p className="t-label min-w-0 flex-1 font-normal text-ink-soft" aria-live="polite">
            {mic === "recording" && t("voice_listening")}
            {mic === "busy" && t("transcribing")}
            {(mic === "failed" || speech.error === "nothing") && t(speech.error === "blocked" ? "voice_mic_blocked" : "transcribe_failed")}
            {mic === "no_key" && t("speak_no_key")}
          </p>
        </div>
      )}
      <p className="t-label mt-2 font-normal text-ink-soft">{t("wispr_hint")}</p>
    </div>
  );
}

/* ── Quick-problem chips ────────────────────────────────────────────── */
export function QuickChips({ text, onText }: { text: string; onText: (s: string) => void }) {
  const { t } = useUi();
  return (
    <fieldset>
      <legend className="t-label mb-2">{t("quick_label")}</legend>
      <div className="flex flex-wrap gap-2">
        {CHIPS.map((c) => {
          const fill = t(`chip_${c}_text`);
          return (
            <button key={c} type="button" className="chip" aria-pressed={text.trim() === fill} onClick={() => onText(fill)}>
              {t(`chip_${c}`)}
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}

/* ── Farm location ──────────────────────────────────────────────────── */
interface PlaceProps {
  stateName: string;
  district: string;
  onPlace: (state: string, district: string) => void;
  /** The phone's GPS fix, when "Use my location" got one (for the crop-loss record). */
  onFix?: (fix: DeviceFix) => void;
  /** keeps the select ids unique when a second picker is on the page (the Ask screen's) */
  idPrefix?: string;
}
export function PlaceField({ stateName, district, onPlace, onFix, idPrefix = "" }: PlaceProps) {
  const { t, meta, backend } = useUi();
  const [status, setStatus] = useState<{ kind: "busy" | "ok" | "fail"; text?: string } | null>(null);
  const states = Object.keys(meta.states);
  const districts = meta.states[stateName] ?? [];

  const apply = (r: Awaited<ReturnType<typeof backend.locate>>) => {
    if ("state" in r && meta.states[r.state]) {
      const d = meta.states[r.state].includes(r.district) ? r.district : meta.states[r.state][0];
      onPlace(r.state, d);
      setStatus({ kind: "ok", text: t("located", { district: d, state: r.state }) });
      return true;
    }
    return false;
  };
  const locate = async () => {
    setStatus({ kind: "busy" });
    const viaIp = async () => {
      try {
        if (!apply(await backend.locate())) setStatus({ kind: "fail" });
      } catch {
        setStatus({ kind: "fail" });
      }
    };
    if (!navigator.geolocation) return viaIp();
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        onFix?.({ lat: pos.coords.latitude, lon: pos.coords.longitude, accuracy: pos.coords.accuracy });
        try {
          if (!apply(await backend.locate(pos.coords.latitude, pos.coords.longitude))) await viaIp();
        } catch {
          await viaIp();
        }
      },
      () => void viaIp(),
      { timeout: 9000, maximumAge: 600000 },
    );
  };

  return (
    <fieldset>
      <legend className="t-label mb-2">{t("place_label")}</legend>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <SelectField id={`${idPrefix}state`} label={t("state")} value={stateName} options={states} onChange={(s) => onPlace(s, meta.states[s]?.[0] ?? "")} />
        <SelectField id={`${idPrefix}district`} label={t("district")} value={district} options={districts} onChange={(d) => onPlace(stateName, d)} />
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
        <button type="button" className="btn btn-line" onClick={locate} disabled={status?.kind === "busy"}>
          {status?.kind === "busy" ? <Working /> : <MapPin className="size-5" aria-hidden="true" />}
          <span>{t("locate")}</span>
        </button>
        <p className="t-label min-w-0 flex-1 font-normal text-ink-soft" aria-live="polite">
          {status?.kind === "busy" && t("locating")}
          {status?.kind === "ok" && status.text}
          {status?.kind === "fail" && t("locate_failed")}
        </p>
      </div>
    </fieldset>
  );
}

export function SelectField(props: {
  id: string;
  label: string;
  value: string;
  options: string[];
  onChange: (v: string) => void;
  optionLabel?: (o: string) => string;
  lang?: string;
}) {
  return (
    <div className="min-w-0">
      <label htmlFor={props.id} className="mb-1 block text-[15px] leading-snug text-ink-soft">
        {props.label}
      </label>
      <div className="relative">
        <select id={props.id} lang={props.lang} className="field" value={props.value} onChange={(e) => props.onChange(e.target.value)}>
          <option value="">—</option>
          {props.options.map((o) => (
            <option key={o} value={o}>
              {props.optionLabel ? props.optionLabel(o) : o}
            </option>
          ))}
        </select>
        <ChevronDown className="pointer-events-none absolute right-3 top-1/2 size-5 -translate-y-1/2 text-ink-soft" aria-hidden="true" />
      </div>
    </div>
  );
}

/* ── Switches ───────────────────────────────────────────────────────── */
function Toggle(props: { id: string; on: boolean; onChange: (b: boolean) => void; label: string; hint?: ReactNode }) {
  const { id, on, onChange, label, hint } = props;
  return (
    <div className="flex items-start gap-3">
      <SwitchPrimitive.Root
        id={id}
        checked={on}
        onCheckedChange={onChange}
        aria-describedby={hint ? `${id}-hint` : undefined}
        className={cn(
          "relative mt-1 inline-flex h-7 w-12 shrink-0 items-center rounded-full border-[1.5px] transition-colors",
          "after:absolute after:-inset-2.5 after:content-['']",
          on ? "border-ink bg-ink" : "border-field bg-card",
        )}
      >
        <SwitchPrimitive.Thumb
          className={cn(
            "block size-5 rounded-full transition-transform",
            on ? "translate-x-[22px] bg-paper" : "translate-x-[2px] bg-field",
          )}
        />
      </SwitchPrimitive.Root>
      <div className="min-w-0">
        <label htmlFor={id} className="block cursor-pointer font-medium">
          {label}
        </label>
        <p id={`${id}-hint`} className="t-label font-normal text-ink-soft" aria-live="polite">
          {hint}
        </p>
      </div>
    </div>
  );
}

export function OfflineField({ on, onChange }: { on: boolean; onChange: (b: boolean) => void }) {
  const { t } = useUi();
  return <Toggle id="offline" on={on} onChange={onChange} label={t("offline")} hint={t("offline_hint")} />;
}

/** "Add my location to the loss record": sends the phone's GPS fix with the photo. */
export function LossLocationField(props: { on: boolean; fix: DeviceFix | null; state: "idle" | "busy" | "failed"; onChange: (b: boolean) => void }) {
  const { on, fix, state, onChange } = props;
  const { t } = useUi();
  const hint =
    state === "busy" ? t("locating")
    : state === "failed" ? t("locate_failed")
    : on && fix ? (
      <span className="t-num font-normal" lang="en">
        {fix.lat.toFixed(4)}, {fix.lon.toFixed(4)} · ±{numberFmt("en", Math.round(fix.accuracy))} m
      </span>
    ) : null;
  return <Toggle id="loss-location" on={on} onChange={onChange} label={t("loss_add_location")} hint={hint} />;
}

/* ── Get advice ─────────────────────────────────────────────────────── */
export function SubmitButton(props: { ready: boolean; busy: boolean; onSubmit: () => void; hintId: string; className?: string }) {
  const { ready, busy, onSubmit, hintId, className } = props;
  const { t } = useUi();
  return (
    <div className={className}>
      <button
        type="button"
        className="btn btn-primary min-h-14 w-full text-[19px]"
        disabled={!ready || busy}
        aria-busy={busy}
        aria-describedby={!ready && !busy ? hintId : undefined}
        onClick={onSubmit}
      >
        {busy && <Working />}
        <span>{busy ? t("submitting") : t("submit")}</span>
      </button>
      {!ready && !busy && (
        <p id={hintId} className="t-label mt-2 font-normal text-ink-soft">
          {t("need_input")}
        </p>
      )}
    </div>
  );
}
