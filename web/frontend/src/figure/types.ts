// Contract between the page and the farm figure. The figure owns its card (corner labels and readout).

export type StageKey = "orchestrator" | "vision" | "knowledge" | "compliance" | "output";
export type StageState = "idle" | "active" | "done" | "skipped";

export const STAGE_KEYS: StageKey[] = ["orchestrator", "vision", "knowledge", "compliance", "output"];

export interface FigureRun {
  /** Increments on every submit; a new id resets the figure and starts a new flight. */
  id: number;
  stages: Record<StageKey, StageState>;
  /** The `data` object of each stage's `done` event from /api/diagnose. */
  data: Partial<Record<StageKey, Record<string, unknown>>>;
  /** Object URL of the farmer's photo, shown in the drone's scan window. */
  photoUrl?: string | null;
  /** Set when the stream ends: "ok" after a result, "error" after an error event. */
  outcome?: "ok" | "error" | null;
}

export interface FigureLabels {
  /** WEB_STRINGS.fig_title */
  title: string;
  /** WEB_STRINGS.fig_idle */
  idle: string;
  /** WEB_STRINGS.fig_done */
  done: string;
  /** WEB_STRINGS.stage_skipped */
  skipped: string;
  /** WEB_STRINGS.confidence ("How sure") */
  confidence: string;
  /** WEB_STRINGS.stage_orchestrator … stage_output */
  stages: Record<StageKey, string>;
  /** Optional: WEB_STRINGS.fig_risks ("{n} weather risks"), shown in the readout after knowledge. */
  risks?: string;
  /** Optional: a short hint under the figure (bottom-left corner). */
  hint?: string;
  /** Optional: WEB_STRINGS.safety_ok, shown in the readout after compliance passes. */
  safe?: string;
  /** Optional: WEB_STRINGS.safety_blocked, shown in the readout when a banned pesticide is removed. */
  blocked?: string;
}

export interface FarmFigureProps {
  /** null while nothing has been submitted: the figure plays its idle tour. */
  run: FigureRun | null;
  labels: FigureLabels;
  /** Fired once per run, when the figure has finished playing the output station (or at once under reduced motion). */
  onPlayed?: (runId: number) => void;
  className?: string;
}
