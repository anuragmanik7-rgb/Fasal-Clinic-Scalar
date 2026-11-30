import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { STAGE_KEYS, type FigureRun, type StageKey } from "@/figure/types";
import { cn } from "@/lib/utils";
import { useUi } from "@/lib/ui";
import { numberFmt } from "@/lib/text";
import { StateMark, type MarkState } from "./marks";

interface Props {
  run: FigureRun | null;
  /** `t` (seconds since start) of each stage event. */
  times: Partial<Record<StageKey, number>>;
}

const STATE_WORD: Record<MarkState, string> = {
  idle: "state_waiting",
  active: "state_working",
  done: "state_done",
  skipped: "stage_skipped",
  stopped: "state_stopped",
};

const GAP = 16;

/** The five stations under the figure, each with its live state. */
export function StageLegend({ run, times }: Props) {
  const { t, lang } = useUi();
  const list = useRef<HTMLOListElement>(null);
  const probe = useRef<HTMLSpanElement>(null);
  // The stations sit in one row on desktop, unless a single word of some label is wider than a column
  // (long Tamil, Telugu, Kannada or Odia words): then they stack, so no word is ever broken.
  const [row, setRow] = useState(false);
  const words = useMemo(
    () => [...STAGE_KEYS.map((k) => t(`stage_${k}`)), t("stage_skipped")].flatMap((s) => s.split(/\s+/)).filter(Boolean),
    [t],
  );

  useLayoutEffect(() => {
    const measure = () => {
      const l = list.current;
      const p = probe.current;
      if (!l || !p) return;
      if (!window.matchMedia("(min-width: 1024px)").matches) return setRow(false);
      const col = (l.getBoundingClientRect().width - GAP * 4) / 5;
      const widest = Math.max(0, ...Array.from(p.children, (c) => c.getBoundingClientRect().width));
      setRow(widest <= col);
    };
    measure();
    const ro = new ResizeObserver(measure);
    if (list.current) ro.observe(list.current);
    void document.fonts?.ready.then(measure);
    return () => ro.disconnect();
  }, [words]);

  const states = STAGE_KEYS.map((k): MarkState => {
    const s = run?.stages[k] ?? "idle";
    if (run?.outcome === "error" && s === "active") return "stopped";
    return s;
  });

  // Per-stage duration from the cumulative `t` values.
  let prev = 0;
  const durations = STAGE_KEYS.map((k) => {
    const at = times[k];
    if (at == null || run?.stages[k] !== "done") {
      if (at != null) prev = at;
      return null;
    }
    const d = Math.max(0, at - prev);
    prev = at;
    return d;
  });

  return (
    <div className="relative">
      <span ref={probe} aria-hidden="true" className="t-label pointer-events-none invisible absolute left-0 top-0 h-0 w-0 overflow-hidden whitespace-nowrap font-semibold">
        {words.map((w, i) => (
          <span key={i} className="inline-block">
            {w}
          </span>
        ))}
      </span>
      <ol
        ref={list}
        className={cn("grid", row ? "grid-cols-5" : "grid-cols-1 sm:grid-cols-2 sm:gap-x-6")}
        style={row ? { columnGap: GAP } : undefined}
        aria-label={t("fig_title")}
      >
        {STAGE_KEYS.map((k, i) => {
          const st = states[i];
          const dur = durations[i];
          const lit = st === "active" || st === "done";
          return (
            <li
              key={k}
              className={cn("relative flex min-w-0", row ? "flex-col gap-1.5" : "gap-3 border-t border-rule py-2 first:border-t-0 sm:[&:nth-child(2)]:border-t-0")}
              aria-label={`${t(`stage_${k}`)}: ${t(STATE_WORD[st])}`}
            >
              {/* route line between the stations */}
              {row && i < STAGE_KEYS.length - 1 && (
                <span
                  aria-hidden="true"
                  className={cn(
                    "absolute left-7 top-[9px] h-0 border-t-[1.5px]",
                    st === "done" || st === "skipped" ? "border-solid border-ink/70" : "border-dashed border-field/60",
                  )}
                  style={{ right: -GAP + 4 }}
                />
              )}
              <span className="relative flex items-center">
                <StateMark key={st} state={st} className={cn("relative", row && "bg-paper")} />
              </span>
              <span className="min-w-0 flex-1">
                <span className={cn("t-label block", lit ? "text-ink" : "text-ink-soft", st === "active" && "font-semibold")}>
                  {t(`stage_${k}`)}
                </span>
                {st === "skipped" && <span className="block text-[15px] leading-snug text-ink-soft">{t("stage_skipped")}</span>}
                {dur != null && (
                  <span className="t-num block text-[15px] leading-snug text-ink-soft" lang="en">
                    {numberFmt(lang, dur, 1)} s
                  </span>
                )}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
