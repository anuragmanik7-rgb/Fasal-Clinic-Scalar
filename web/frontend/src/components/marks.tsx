// Small hand-drawn SVG marks. Colour comes from the palette classes, never from raw values.
import { cn } from "@/lib/utils";

export type MarkState = "idle" | "active" | "done" | "skipped" | "stopped";

/** The legend's live state mark: waiting ring, working haldi ring, done dhaan tick, skipped dashed, stopped laterite. */
export function StateMark({ state, className }: { state: MarkState; className?: string }) {
  return (
    <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true" className={cn("shrink-0 overflow-visible", className)}>
      {state === "idle" && <circle cx="10" cy="10" r="6.5" fill="none" className="stroke-field" strokeWidth="1.6" />}
      {state === "active" && (
        <g>
          <circle cx="10" cy="10" r="7.5" fill="none" className="stroke-haldi/30" strokeWidth="2.4" />
          <circle
            cx="10"
            cy="10"
            r="7.5"
            fill="none"
            className="stroke-haldi mark-spin"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeDasharray="14 33.1"
          />
          <circle cx="10" cy="10" r="3" className="fill-haldi" />
        </g>
      )}
      {state === "done" && (
        <g className="mark-pop">
          <circle cx="10" cy="10" r="8.5" className="fill-dhaan" />
          <path d="M6 10.4l2.7 2.7L14.2 7.4" fill="none" className="stroke-card" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" />
        </g>
      )}
      {state === "skipped" && (
        <g>
          <circle cx="10" cy="10" r="7" fill="none" className="stroke-ink-soft" strokeWidth="1.5" strokeDasharray="2.2 2.4" />
          <path d="M6.5 10h7" className="stroke-ink-soft" strokeWidth="1.8" strokeLinecap="round" />
        </g>
      )}
      {state === "stopped" && (
        <g className="mark-pop">
          <circle cx="10" cy="10" r="8.5" className="fill-laterite" />
          <path d="M10 5.6v5.4" className="stroke-card" strokeWidth="2.2" strokeLinecap="round" />
          <circle cx="10" cy="14.1" r="1.25" className="fill-card" />
        </g>
      )}
    </svg>
  );
}

/** A small drawn arrow for data rows ("now" to "after", "banned" to "use instead"). */
export function RowArrow({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 12" width="24" height="12" aria-hidden="true" className={cn("shrink-0", className)}>
      <path d="M1 6h20M16 1.5L21 6l-5 4.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** A spinning ring for buttons that are working. */
export function Working({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true" className={cn("shrink-0", className)}>
      <circle cx="10" cy="10" r="7" fill="none" stroke="currentColor" strokeOpacity="0.3" strokeWidth="2.2" />
      <circle cx="10" cy="10" r="7" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeDasharray="12 32" className="mark-spin" />
    </svg>
  );
}
