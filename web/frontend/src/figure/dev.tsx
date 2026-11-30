// Dev-only harness for the farm figure: plays scripted runs. Not part of the bundle.
import { StrictMode, useCallback, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import FarmFigure from "./FarmFigure";
import { STAGE_KEYS, type FigureRun, type StageKey, type StageState } from "./types";

const labels = {
  title: "How your leaf is checked",
  idle: "Waiting for a leaf",
  done: "Advice ready",
  skipped: "Skipped, no photo",
  confidence: "How sure",
  safe: "No banned pesticides in this advice",
  risks: "{n} weather risks",
  blocked: "Banned pesticide removed from this advice",
  stages: {
    orchestrator: "Reading your request",
    vision: "Looking at the leaf",
    knowledge: "Checking weather and crop records",
    compliance: "Removing banned pesticides",
    output: "Writing your advice",
  } as Record<StageKey, string>,
};

const blank = (): Record<StageKey, StageState> => ({ orchestrator: "idle", vision: "idle", knowledge: "idle", compliance: "idle", output: "idle" });

function App() {
  const [run, setRun] = useState<FigureRun | null>(null);
  const [log, setLog] = useState<string[]>([]);
  const timers = useRef<number[]>([]);
  const play = useCallback((kind: "ok" | "blocked" | "text" | "error" | "fast") => {
    timers.current.forEach(clearTimeout);
    timers.current = [];
    const id = Date.now();
    let cur: FigureRun = { id, stages: blank(), data: {}, outcome: null };
    cur.stages.orchestrator = "active";
    setRun(cur);
    const delays: Record<StageKey, number> = kind === "fast" ? { orchestrator: 200, vision: 300, knowledge: 100, compliance: 50, output: 80 } : { orchestrator: 1200, vision: 3500, knowledge: 2200, compliance: 900, output: 1600 };
    const data: Record<StageKey, Record<string, unknown>> = {
      orchestrator: { route: kind === "text" ? "knowledge_first" : "vision_first", lang: "en" },
      vision: { label: "tomato_early_blight", name: "Tomato Early Blight", confidence: 0.87, source: "vit" },
      knowledge: { temp_c: 31.4, rain_mm: 4, market: { advice: kind === "blocked" ? "sell" : "wait", price: 1917, change_pct: 6.2 }, alerts: { high: kind === "ok" ? 1 : 0, medium: 1 } },
      compliance: { allowed: kind !== "blocked", violations: kind === "blocked" ? 1 : 0 },
      output: {},
    };
    let t = 0;
    STAGE_KEYS.forEach((key, i) => {
      if (kind === "text" && key === "vision") {
        timers.current.push(window.setTimeout(() => {
          cur = { ...cur, stages: { ...cur.stages, vision: "skipped", knowledge: "active" } };
          setRun(cur);
        }, t + 10));
        return;
      }
      t += delays[key];
      if (kind === "error" && key === "knowledge") {
        timers.current.push(window.setTimeout(() => {
          cur = { ...cur, outcome: "error" };
          setRun(cur);
          setLog((l) => [...l, "error"]);
        }, t));
        return;
      }
      if (kind === "error" && i > 2) return;
      timers.current.push(window.setTimeout(() => {
        const stages = { ...cur.stages, [key]: "done" as StageState };
        const nextKey = STAGE_KEYS[i + 1];
        if (nextKey && stages[nextKey] === "idle") stages[nextKey] = "active";
        cur = { ...cur, stages, data: { ...cur.data, [key]: data[key] }, outcome: key === "output" ? "ok" : null };
        setRun(cur);
      }, t));
    });
  }, []);
  return (
    <div>
      <div className="bar">
        <button onClick={() => play("ok")}>Run: photo, safe</button>
        <button onClick={() => play("blocked")}>Run: banned pesticide</button>
        <button onClick={() => play("text")}>Run: text only</button>
        <button onClick={() => play("fast")}>Run: fast events</button>
        <button onClick={() => play("error")}>Run: error</button>
        <button onClick={() => setRun(null)}>Idle tour</button>
        <button onClick={() => { const h = document.documentElement; h.dataset.theme = h.dataset.theme === "dark" ? "light" : "dark"; }}>Theme</button>
      </div>
      <div style={{ maxWidth: 980 }}>
        <FarmFigure run={run} labels={labels} onPlayed={(id) => setLog((l) => [...l, `played ${id}`])} />
      </div>
      <pre id="log">{log.join("\n")}</pre>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
