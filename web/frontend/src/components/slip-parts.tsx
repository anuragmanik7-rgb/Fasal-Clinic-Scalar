// Ruled rows and small bar gauges shared by the slip's sections.
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2.5">
      <dt className="text-[15px] leading-snug text-ink-soft">{label}</dt>
      <dd className="min-w-0">{children}</dd>
    </div>
  );
}

const TONE = { ink: "bg-ink", soft: "bg-ink-soft", dhaan: "bg-dhaan" } as const;

/** A 0–100 value on a short track with quarter ticks. */
export function Gauge({ value, label, tone }: { value: number; label: string; tone: keyof typeof TONE }) {
  const v = Math.max(0, Math.min(100, value));
  return (
    <span className="inline-flex items-center gap-2">
      <span className="relative h-2 w-24 overflow-hidden rounded-full bg-rule" aria-hidden="true">
        <span className={cn("absolute inset-y-0 left-0 rounded-full", TONE[tone])} style={{ width: `${v}%` }} />
        <Quarters />
      </span>
      <span className="t-num min-w-[3ch] text-[17px]">{label}</span>
    </span>
  );
}

/** A low–high range on the same 0–100 track: an estimate shown as the spread it really is. */
export function RangeGauge({ low, high, label }: { low: number; high: number; label: string }) {
  const lo = Math.max(0, Math.min(100, low));
  const hi = Math.max(lo, Math.min(100, high));
  return (
    <span className="inline-flex items-center gap-2">
      <span className="relative h-2 w-24 overflow-hidden rounded-full bg-rule" aria-hidden="true">
        <span className="absolute inset-y-0 rounded-full bg-ink" style={{ left: `${lo}%`, width: `${Math.max(hi - lo, 2)}%` }} />
        <Quarters />
      </span>
      <span className="t-num text-[17px]">{label}</span>
    </span>
  );
}

function Quarters() {
  return (
    <>
      {[25, 50, 75].map((p) => (
        <span key={p} className="absolute inset-y-0 w-px bg-card" style={{ left: `${p}%` }} />
      ))}
    </>
  );
}
