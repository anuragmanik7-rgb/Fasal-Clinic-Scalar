// The farm diorama, live. Static art is built once; moving parts are rebuilt or moved on refs each frame,
// never through React state. The drone follows the real pipeline: it flies to each place as that agent starts,
// plays the place's action when the agent finishes, and reports back with onPlayed once the advice is pinned.
import { useEffect, useMemo, useRef, useState } from "react";
import "./kit/iso.css";
import "./farm.css";
import * as F from "./farm.mjs";
import { STAGE_KEYS, type FarmFigureProps, type FigureRun, type StageKey } from "./types";

type V3 = [number, number, number];
type Spring = { x: number; v: number; target: number };

const CRUISE = 88;
const DRONE_SCALE = 1.4;
const ACT_SECONDS: Record<StageKey, number> = { orchestrator: 0.9, vision: 0.9, knowledge: 1.1, compliance: 1.2, output: 1.5 };
const TOUR_DWELL = 3.4;
const spring = (x: number): Spring => ({ x, v: 0, target: x });

function step(s: Spring, dt: number, stiffness: number) {
  const damping = 2 * Math.sqrt(stiffness);
  const n = 4;
  for (let i = 0; i < n; i++) {
    const a = (s.target - s.x) * stiffness - s.v * damping;
    s.v += (a * dt) / n;
    s.x += (s.v * dt) / n;
  }
  if (Math.abs(s.target - s.x) < 1e-4 && Math.abs(s.v) < 1e-4) {
    s.x = s.target;
    s.v = 0;
  }
}

function resolveTheme(): "light" | "dark" {
  const set = document.documentElement.dataset.theme;
  if (set === "light" || set === "dark") return set;
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

const pct = (v: unknown) => (typeof v === "number" && isFinite(v) ? Math.round(v * 100) : null);
const num = (v: unknown) => (typeof v === "number" && isFinite(v) ? v : null);

export default function FarmFigure({ run, labels, onPlayed, className }: FarmFigureProps) {
  const built = useMemo(() => F.buildFarm(), []);
  const stageRef = useRef<HTMLDivElement>(null);
  const readoutRef = useRef<HTMLSpanElement>(null);
  const runRef = useRef<FigureRun | null>(run);
  const labelsRef = useRef(labels);
  const playedRef = useRef(onPlayed);
  const kickRef = useRef<() => void>(() => {});
  const [theme, setTheme] = useState<"light" | "dark">(() => (typeof document === "undefined" ? "light" : resolveTheme()));

  runRef.current = run;
  labelsRef.current = labels;
  playedRef.current = onPlayed;

  useEffect(() => kickRef.current(), [run, labels]);

  useEffect(() => {
    const update = () => setTheme(resolveTheme());
    const mo = new MutationObserver(update);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    mq?.addEventListener?.("change", update);
    return () => {
      mo.disconnect();
      mq?.removeEventListener?.("change", update);
    };
  }, []);

  useEffect(() => {
    const host = stageRef.current;
    if (!host) return;
    const svg = host.querySelector("svg") as SVGSVGElement;
    const q = <T extends Element = SVGElement>(sel: string) => host.querySelector(sel) as T | null;
    const slots: Record<string, SVGGElement | null> = {};
    host.querySelectorAll<SVGGElement>("[data-slot]").forEach((el) => (slots[el.dataset.slot as string] = el));
    const drone = q<SVGGElement>('[data-move="drone"]')!;
    const shadow = q<SVGGElement>('[data-move="drone-shadow"]')!;
    const shadowPath = shadow.querySelector("path") as SVGPathElement;
    const cart = q<SVGGElement>('[data-move="cart"]')!;
    const lamps: Partial<Record<StageKey, SVGGElement>> = {};
    host.querySelectorAll<SVGGElement>("[data-lamp]").forEach((el) => (lamps[el.dataset.lamp as StageKey] = el));
    const flows: Record<string, SVGGElement | null> = {};
    host.querySelectorAll<SVGGElement>("[data-flow]").forEach((el) => (flows[el.dataset.flow as string] = el));
    const sick = q<SVGGElement>('[data-part="sick"]');
    const officeWindows = q<SVGGElement>(".office-windows");
    const bulb = q<SVGGElement>(".bulb");
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    const [ox, oy] = F.origin();
    const grow = `translate(${ox.toFixed(2)} ${oy.toFixed(2)}) scale(${DRONE_SCALE}) translate(${(-ox).toFixed(2)} ${(-oy).toFixed(2)})`;

    const setAttr = (el: Element | null | undefined, name: string, on: boolean) => {
      if (!el) return;
      if (on) el.hasAttribute(name) || el.setAttribute(name, "");
      else el.hasAttribute(name) && el.removeAttribute(name);
    };
    const cache: Record<string, string> = {};
    const fill = (name: string, markup: string) => {
      const el = slots[name];
      if (!el || cache[name] === markup) return;
      cache[name] = markup;
      el.innerHTML = markup;
    };

    // ── State ────────────────────────────────────────────────────────────
    const pos: [Spring, Spring, Spring] = [spring(F.DRONE_HOME[0]), spring(F.DRONE_HOME[1]), spring(F.DRONE_HOME[2])];
    let goal: V3 = [...F.DRONE_HOME];
    let spin = 0;
    let spinRate = 0;
    let cups = 0.3;
    let cupsRate = 0.8;
    const vane = spring(0.6);
    const gateA = spring(1);
    const gateB = spring(0);
    const barrier = spring(0);
    const cartX = spring(0);
    let roll = 0;
    const beam = spring(0.12);
    const scan = spring(0);
    let soundOn = false;
    let soundPhase = 0;
    let notice = false;
    let checkpost: "" | "go" | "stop" = "";
    let bannedOn = false;
    let sickOn = false;
    let officeOn = false;
    let bulbOn = false;
    let flowOn = { main: true, field: true, bypass: false };
    const lampState: Record<StageKey, string> = { orchestrator: "idle", vision: "idle", knowledge: "idle", compliance: "idle", output: "idle" };

    // Sequencing for a real run.
    let runId = -1;
    const shown = new Set<StageKey>();
    let acting: { key: StageKey; t: number } | null = null;
    let playedId = -1;
    let readout = "";
    let hurry = 1;
    let weatherHigh = false;
    // Idle tour.
    let tourIndex = 0;
    let tourT = 0;
    let tourArrive = -1;
    let clock = 0;
    let zoom = { cx: F.WIDTH / 2, cy: F.HEIGHT / 2, k: 1 };

    const resetVisuals = () => {
      gateA.target = 0;
      gateB.target = 0;
      flowOn = { main: true, field: false, bypass: false };
      barrier.target = 0;
      cartX.target = 0;
      beam.target = 0.12;
      scan.target = 0;
      soundOn = false;
      notice = false;
      checkpost = "";
      bannedOn = false;
      sickOn = false;
      officeOn = false;
      bulbOn = false;
      cupsRate = 0.8;
      for (const key of STAGE_KEYS) lampState[key] = "idle";
      weatherHigh = false;
    };

    const hoverOf = (key: StageKey): V3 => [...F.STATIONS[key].hover];
    const arrived = () => Math.hypot(pos[0].x - goal[0], pos[1].x - goal[1], pos[2].x - goal[2]) < 4;

    const describe = (key: StageKey, r: FigureRun, done: boolean) => {
      const L = labelsRef.current;
      const data = (r.data[key] || {}) as Record<string, unknown>;
      if (!done) return L.stages[key];
      if (key === "vision") {
        const p = pct(data.confidence);
        const name = typeof data.name === "string" && data.name ? data.name : L.stages.vision;
        return p === null ? name : `${name} · ${L.confidence} ${p}%`;
      }
      if (key === "knowledge") {
        const t = num(data.temp_c);
        const rain = num(data.rain_mm);
        const market = (data.market || {}) as Record<string, unknown>;
        const price = num(market.price);
        const parts: string[] = [];
        const alerts = (data.alerts || {}) as Record<string, unknown>;
        const risks = (num(alerts.high) ?? 0) + (num(alerts.medium) ?? 0);
        if (risks > 0 && L.risks) parts.push(L.risks.replace("{n}", String(risks)));
        if (t !== null) parts.push(rain === null ? `${Math.round(t)}°C` : `${Math.round(t)}°C · ${rain} mm`);
        if (price !== null) parts.push(`₹${Math.round(price).toLocaleString("en-IN")}`);
        return parts.length ? parts.join(" · ") : L.stages.knowledge;
      }
      if (key === "compliance") {
        if (data.allowed === false) return L.blocked ?? L.stages.compliance;
        return L.safe ?? L.stages.compliance;
      }
      if (key === "output") return L.done;
      return L.stages[key];
    };

    // Start the action a place plays when its agent has finished.
    const startAct = (key: StageKey, r: FigureRun) => {
      acting = { key, t: 0 };
      const data = (r.data[key] || {}) as Record<string, unknown>;
      if (key === "orchestrator") {
        const photo = r.stages.vision !== "skipped" && data.route !== "knowledge_first";
        gateA.target = photo ? 1 : 0;
        gateB.target = photo ? 0 : 1;
        flowOn = { main: true, field: photo, bypass: !photo };
      } else if (key === "vision") {
        sickOn = true;
        scan.target = 0;
      } else if (key === "knowledge") {
        // The mandi balance tips toward selling, or holds the other way for "wait".
        const advice = ((data.market || {}) as Record<string, unknown>).advice;
        beam.target = advice === "wait" ? 0.17 : advice === "no_data" || advice === undefined ? -0.06 : -0.17;
        vane.target = vane.target + 1.4;
        cupsRate = 3;
        weatherHigh = (num(((data.alerts || {}) as Record<string, unknown>).high) ?? 0) > 0;
      } else if (key === "compliance") {
        if (data.allowed === false) {
          checkpost = "stop";
          bannedOn = true;
        } else {
          checkpost = "go";
          barrier.target = F.BARRIER_UP;
        }
      } else if (key === "output") {
        notice = true;
        soundOn = true;
      }
    };
    const finishAct = (key: StageKey) => {
      shown.add(key);
      // A high weather risk leaves the weather station's lamp burning laterite.
      lampState[key] = key === "knowledge" && weatherHigh ? "alert" : "done";
      if (key === "orchestrator") bulbOn = false;
      if (key === "knowledge") officeOn = false;
      if (key === "compliance" && checkpost === "go") cartX.target = 1;
      if (key === "output") soundOn = false;
      acting = null;
    };
    // While an agent is still working at a place.
    const working = (key: StageKey) => {
      lampState[key] = "active";
      if (key === "orchestrator") bulbOn = true;
      if (key === "vision") scan.target = arrived() ? 0.75 + 0.25 * Math.sin(clock * 5) : 0;
      if (key === "knowledge") {
        cupsRate = 9;
        officeOn = arrived();
      }
      if (key === "output") soundOn = arrived();
    };

    const runFrame = (dt: number) => {
      const r = runRef.current;
      if (!r) return false;
      if (r.id !== runId) {
        runId = r.id;
        shown.clear();
        acting = null;
        resetVisuals();
      }
      // Skipped stages are shown at once.
      for (const key of STAGE_KEYS) if (r.stages[key] === "skipped" && !shown.has(key)) {
        shown.add(key);
        lampState[key] = "skipped";
      }
      const next = STAGE_KEYS.find((key) => !shown.has(key) && r.stages[key] !== "idle");
      // Behind the real pipeline? Fly and act faster until the figure catches up.
      const backlog = STAGE_KEYS.filter((key) => !shown.has(key) && r.stages[key] === "done").length + (r.outcome ? 1 : 0);
      hurry = backlog >= 2 ? 2.2 : 1;
      if (acting) {
        acting.t += dt * hurry;
        readout = describe(acting.key, r, true);
        if (acting.t >= ACT_SECONDS[acting.key]) finishAct(acting.key);
      } else if (next && r.outcome === "error" && r.stages[next] !== "done") {
        // The run failed at this stage: stop working there and fly home.
        if (lampState[next] === "active") lampState[next] = "idle";
        scan.target = 0;
        soundOn = false;
        officeOn = false;
        bulbOn = false;
        cupsRate = 0.8;
        goal = [...F.DRONE_HOME];
        readout = describe(next, r, false);
        if (playedId !== r.id) {
          playedId = r.id;
          playedRef.current?.(r.id);
        }
      } else if (next) {
        goal = hoverOf(next);
        working(next);
        readout = describe(next, r, false);
        if (arrived() && r.stages[next] === "done") startAct(next, r);
      } else {
        const allShown = STAGE_KEYS.every((key) => shown.has(key));
        if (r.outcome && (allShown || r.outcome === "error")) {
          goal = [...F.DRONE_HOME];
          if (playedId !== r.id) {
            playedId = r.id;
            playedRef.current?.(r.id);
          }
          if (allShown && r.outcome === "ok") readout = labelsRef.current.done;
        }
      }
      return true;
    };

    const tourFrame = (dt: number) => {
      runId = -1;
      tourT += dt;
      const key = STAGE_KEYS[tourIndex];
      goal = hoverOf(key);
      for (const other of STAGE_KEYS) lampState[other] = other === key ? "active" : "idle";
      readout = labelsRef.current.stages[key];
      const here = arrived();
      if (here && tourArrive < 0) tourArrive = tourT;
      const t = tourArrive < 0 ? 0 : tourT - tourArrive;
      gateA.target = 1;
      gateB.target = 0;
      flowOn = { main: true, field: true, bypass: false };
      scan.target = key === "vision" && here ? 0.75 + 0.25 * Math.sin(clock * 5) : 0;
      sickOn = key === "vision" && here && t > 1.4;
      officeOn = key === "knowledge" && here;
      cupsRate = key === "knowledge" && here ? 7 : 0.8;
      beam.target = key === "knowledge" && here && t > 1.2 ? -0.17 : 0.12;
      barrier.target = key === "compliance" && here && t > 1 && t < 2.8 ? F.BARRIER_UP : 0;
      checkpost = key === "compliance" && here && t > 1 ? "go" : "";
      soundOn = key === "output" && here;
      notice = key === "output" && here && t > 1.2;
      bulbOn = key === "orchestrator" && here;
      bannedOn = false;
      cartX.target = 0;
      if ((tourArrive >= 0 && t > TOUR_DWELL) || tourT > 10) {
        tourT = 0;
        tourArrive = -1;
        tourIndex = (tourIndex + 1) % STAGE_KEYS.length;
      }
    };

    const draw = () => {
      const p: V3 = [pos[0].x, pos[1].x, pos[2].x];
      const bob = spinRate > 1 && arrived() ? Math.sin(clock * 2.3) * 0.9 : 0;
      drone.setAttribute("transform", `${F.moveBy([p[0], p[1], p[2] + bob])} ${grow}`);
      shadow.setAttribute("transform", `${F.moveBy([p[0], p[1], 0])} ${grow}`);
      shadowPath.style.opacity = String(0.06 + 0.22 * Math.max(0, 1 - p[2] / 160));
      fill("drone.props", `<path class="iso-line" data-tone="hi" d="${F.propsMarkup(spin)}"/>`);
      const look = F.SICK_PLANT;
      fill("scan", F.scanMarkup([p[0], p[1], p[2] + bob], look, scan.x));
      fill("gate.A", F.gateMarkup("A", gateA.x));
      fill("gate.B", F.gateMarkup("B", gateB.x));
      for (const [name, el] of Object.entries(flows)) setAttr(el, "data-on", flowOn[name as keyof typeof flowOn]);
      fill("wx.cups", F.cupsMarkup(Math.round(cups * 60) / 60));
      fill("wx.vane", F.vaneMarkup(Math.round(vane.x * 100) / 100));
      fill("mandi.beam", F.beamMarkup(Math.round(beam.x * 400) / 400));
      fill("barrier", F.barrierMarkup(Math.round(barrier.x * 200) / 200));
      cart.setAttribute("transform", F.moveBy([-cartX.x * F.CART_TRAVEL, 0, 0]));
      fill("cart", F.cartMarkup(Math.round(roll * 40) / 40, bannedOn));
      fill("sound", soundOn ? F.soundMarkup(soundPhase) : "");
      fill("notice", F.noticeMarkup(notice));
      setAttr(sick, "data-on", sickOn);
      setAttr(officeWindows, "data-on", officeOn);
      setAttr(bulb, "data-on", bulbOn);
      if (checkpost) host.dataset.checkpost = checkpost;
      else delete host.dataset.checkpost;
      for (const key of STAGE_KEYS) {
        const el = lamps[key];
        if (el && el.dataset.state !== lampState[key]) el.dataset.state = lampState[key];
      }
      const out = readoutRef.current;
      const text = readout || labelsRef.current.idle;
      if (out && out.textContent !== text) out.textContent = text;
      // On narrow screens, follow the drone with a closer view.
      const narrow = host.clientWidth < 640;
      const wantK = narrow ? 1.55 : 1;
      const [sx, sy] = F.project(p);
      zoom.k += (wantK - zoom.k) * 0.08;
      const w = F.WIDTH / zoom.k;
      const h = F.HEIGHT / zoom.k;
      const tx = narrow ? sx : F.WIDTH / 2;
      const ty = narrow ? sy + 40 : F.HEIGHT / 2;
      zoom.cx += (Math.min(F.WIDTH - w / 2, Math.max(w / 2, tx)) - zoom.cx) * 0.06;
      zoom.cy += (Math.min(F.HEIGHT - h / 2, Math.max(h / 2, ty)) - zoom.cy) * 0.06;
      const vb = `${(zoom.cx - w / 2).toFixed(1)} ${(zoom.cy - h / 2).toFixed(1)} ${w.toFixed(1)} ${h.toFixed(1)}`;
      if (svg.getAttribute("viewBox") !== vb) svg.setAttribute("viewBox", vb);
    };

    const integrate = (dt: number, calm: boolean) => {
      // Flight: climb to cruise height when far from the goal, then settle onto the hover point.
      const far = Math.hypot(pos[0].x - goal[0], pos[1].x - goal[1]) > 40;
      const zGoal = far ? Math.max(goal[2], CRUISE) : goal[2];
      pos[0].target = goal[0];
      pos[1].target = goal[1];
      pos[2].target = zGoal;
      const atHome = Math.hypot(goal[0] - F.DRONE_HOME[0], goal[1] - F.DRONE_HOME[1], goal[2] - F.DRONE_HOME[2]) < 0.5 && arrived();
      if (calm) {
        pos.forEach((s) => ((s.x = s.target), (s.v = 0)));
        [vane, gateA, gateB, barrier, cartX, beam, scan].forEach((s) => ((s.x = s.target), (s.v = 0)));
        spinRate = 0;
        return;
      }
      // Lift off before moving sideways.
      const onPad = pos[2].x < F.DRONE_HOME[2] + 6 && !atHome;
      const stiff = 5 * hurry * hurry;
      if (onPad) {
        pos[2].target = Math.max(zGoal, F.DRONE_HOME[2] + 12);
        step(pos[2], dt, 6);
      } else pos.forEach((s) => step(s, dt, stiff));
      step(vane, dt, 4);
      step(gateA, dt, 5);
      step(gateB, dt, 5);
      step(barrier, dt, 7);
      const before = cartX.x;
      step(cartX, dt, 1.6);
      roll -= ((cartX.x - before) * F.CART_TRAVEL) / 8;
      step(beam, dt, 14);
      step(scan, dt, 10);
      const wantSpin = atHome ? 0 : 34;
      spinRate += (wantSpin - spinRate) * Math.min(1, dt * 2.5);
      spin += spinRate * dt;
      cups += cupsRate * dt;
      if (soundOn) soundPhase = (soundPhase + dt * 0.9) % 1;
    };

    let frame = 0;
    let last = 0;
    let visible = true;
    const tick = (now: number) => {
      const dt = last ? Math.min((now - last) / 1000, 1 / 20) : 1 / 60;
      last = now;
      clock += dt;
      const calm = !!still?.matches;
      // Reduced motion: no flight and no timed actions; jump straight to the latest state.
      if (calm && runRef.current) {
        for (let i = 0; i < 16; i++) {
          runFrame(2);
          integrate(2, true);
        }
      }
      if (!runFrame(dt)) {
        if (calm) {
          goal = [...F.DRONE_HOME];
          readout = "";
        } else tourFrame(dt);
      }
      integrate(dt, calm);
      draw();
      const r = runRef.current;
      const busy = !calm || (r && r.outcome && playedId !== r.id);
      frame = visible && !document.hidden && (busy || !calm) ? requestAnimationFrame(tick) : 0;
      if (calm && r && r.outcome && playedId !== r.id) {
        playedId = r.id;
        playedRef.current?.(r.id);
      }
    };
    const kick = () => {
      if (!frame && visible && !document.hidden) {
        last = 0;
        frame = requestAnimationFrame(tick);
      }
    };
    kickRef.current = kick;
    const io = new IntersectionObserver((entries) => {
      visible = entries[entries.length - 1].isIntersecting;
      if (visible) kick();
    }, { rootMargin: "80px 0px" });
    io.observe(host);
    const onVis = () => kick();
    document.addEventListener("visibilitychange", onVis);
    const onKey = (event: KeyboardEvent) => {
      if (runRef.current) return;
      const delta = event.key === "ArrowRight" || event.key === "ArrowDown" ? 1 : event.key === "ArrowLeft" || event.key === "ArrowUp" ? -1 : 0;
      if (!delta) return;
      event.preventDefault();
      tourIndex = (tourIndex + delta + STAGE_KEYS.length) % STAGE_KEYS.length;
      tourT = 0;
      tourArrive = -1;
      kick();
    };
    host.addEventListener("keydown", onKey);
    draw();
    kick();
    return () => {
      cancelAnimationFrame(frame);
      io.disconnect();
      document.removeEventListener("visibilitychange", onVis);
      host.removeEventListener("keydown", onKey);
      kickRef.current = () => {};
    };
  }, [built]);

  return (
    <figure className={`farm-card ${className ?? ""}`} data-figure="farm">
      <div className="farm-corners" aria-hidden="true">
        <span className="farm-corner farm-corner-tl">Fig 1</span>
        <span className="farm-corner farm-corner-tr">{labels.title}</span>
      </div>
      <div
        ref={stageRef}
        className="iso farm farm-stage"
        data-theme={theme}
        tabIndex={0}
        aria-label={labels.title}
        dangerouslySetInnerHTML={{ __html: built.svg }}
      />
      <figcaption className="farm-foot">
        <span className="farm-corner farm-corner-bl">{labels.hint ?? ""}</span>
        <span ref={readoutRef} className="farm-corner farm-corner-br" aria-live="polite">
          {labels.idle}
        </span>
      </figcaption>
    </figure>
  );
}
