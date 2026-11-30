// The farm diorama: an architect's-model farm on a board. Five places, one per agent, and a kisan drone that
// carries the request around them. Pure geometry: SVG strings plus per-frame builders for the moving parts.
// World units ≈ 1 px of the model; x and y on the board, z up. The viewer looks from +x +y.
import * as k from "./kit/iso-kit.mjs";
import * as G from "./kit/lathe.mjs";

export const WIDTH = 1000;
export const HEIGHT = 620;
export const AZIMUTH = 45;
export const ELEVATION = 33;

const BOARD = { x: -280, y: -200, w: 560, d: 400, r: 16 };
const BOARD_Z0 = -22;
const EARTH_Z = -6;

const FIELD = { x0: -110, x1: 140, y0: -122, y1: 96 };
const MIDX = 15;
const MIDY = -13;
const BUND = 6;
const BUND_H = 3;

// Water: main channel along the far edge, a branch into the field, a sluice gate on each.
const CH_Y = -172; // channel centre line
const CH_X0 = -244;
const CH_X1 = 152;
const BR_X = -120; // branch centre line
const GATE_A_Y = -148;
const GATE_B_X = -98;

const HUT = { x: -248, y: -136, w: 58, d: 44, r: 1.5 };
const PUMP = { x: -266, y: -186, w: 22, d: 28, r: 1.2 };
const PAD = [-152, -60];
const WX = { x: 194, y: -190, w: 66, d: 58, r: 2 };
const MAST = [244, -176];
const OFFICE = { x: 176, y: -114, w: 56, d: 42, r: 1 };
const MANDI = { x: 186, y: -44, w: 60, d: 36, r: 1 };
const ROAD = { y0: 130, y1: 170 };
const BOOTH = { x: 184, y: 84, w: 28, d: 24, r: 1 };
const PIVOT = [164, 124, 15];
export const BARRIER_UP = 1.36;
const CART_AT = [240, 150];
export const CART_TRAVEL = 190;
const SQUARE = [-212, 112];
const POLE = [-252, 150];
const NOTICE = { x: -170, y: 90, w: 38, d: 2.4, r: 0.6 };

export const STATIONS = {
  orchestrator: { hover: [-138, -128, 58], look: [BR_X, GATE_A_Y, 10] },
  vision: { hover: [62, 34, 64], look: [62, 40, 6] },
  knowledge: { hover: [148, -78, 78], look: [204, -92, 20] },
  compliance: { hover: [104, 94, 60], look: PIVOT },
  output: { hover: [-142, 106, 64], look: [-151, 92, 30] },
};
export const DRONE_HOME = [PAD[0], PAD[1], 5.2];
export const SICK_PLANT = [62, 40];
const LAMPS = {
  orchestrator: [-170, -94],
  vision: [-122, 36],
  knowledge: [170, -54],
  compliance: [222, 70],
  output: [-184, 60],
};

let P;
const S = (paths, style) => k.solidSvg(paths, style);
const L = (d, style) => k.lineSvg(d, style);
const D = (points, style) => k.dotsSvg(points, style);
const at = (p) => k.iso(p, P);
const depth = (p) => k.depthOf(p, P);
const halo = (plan, z, h, blur) =>
  `<path class="iso-halo" d="${k.haloOf(plan, z, h, P)}"${blur ? ` style="filter:blur(${blur}px)"` : ""}/>`;
const slot = (name, inner = "") => `<g data-slot="${name}">${inner}</g>`;
const seg = (a, b) => k.segment(a, b, P);
const loop = (pts) => pts.map((p, i) => seg(p, pts[(i + 1) % pts.length])).join("");
const rect3 = (x0, x1, y, z0, z1) => loop([[x0, y, z0], [x1, y, z0], [x1, y, z1], [x0, y, z1]]);
const rectX = (x, y0, y1, z0, z1) => loop([[x, y0, z0], [x, y1, z0], [x, y1, z1], [x, y0, z1]]);
const slab = (x, y, w, d, z, h, style = {}, steps = 2, bevel = 0) =>
  S(k.slabOf({ x, y, w, d, r: Math.min(0.8, w / 3, d / 3) }, z, h, P, steps, bevel), style);
const post = (x, y, r, z, h, style = {}) => S(k.cylinder(x, y, r, z, h, P, r > 2 ? 20 : 12), { crease: "none", ...style });
const items = [];
const put = (where, svg, bias = 0) => items.push({ d: depth(where) + bias, svg });

// Deterministic jitter.
let seed = 7;
const rand = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;

// ─── Board and terrain ───────────────────────────────────────────────────────
function board() {
  const out = [halo(BOARD, BOARD_Z0, 16, 14)];
  for (const [x, y] of k.corners(BOARD, 34).sort((a, b) => depth([...a, 0]) - depth([...b, 0]))) {
    out.push(S(k.cylinder(x, y, 10, BOARD_Z0 - 6, 2, P, 28), { tone: "lo" }));
    out.push(S(k.cylinder(x, y, 7.6, BOARD_Z0 - 4, 4, P, 28), { tone: "mid" }));
  }
  out.push(S(k.slabOf(BOARD, BOARD_Z0, EARTH_Z - BOARD_Z0, P, 8, 1.4), { tone: "mid", inner: L(k.sideSeam(BOARD, BOARD_Z0 + 5, P, 8), { tone: "faint" }) }));
  const earth = k.insetPlan(BOARD, 4);
  out.push(S(k.slabOf(earth, EARTH_Z, -EARTH_Z, P, 8, 0.8), { tone: "mid", className: "earth" }));
  // Maker's plate on the near face of the board.
  const fy = BOARD.y + BOARD.d;
  out.push(S(k.slabOf({ x: 110, y: fy, w: 64, d: 1, r: 0.4 }, BOARD_Z0 + 3.5, 9, P, 2), { tone: "lo", crease: "none" }));
  out.push(L(rect3(112.5, 171.5, fy + 1, BOARD_Z0 + 4.8, BOARD_Z0 + 11.2), { tone: "faint" }));
  out.push(L([[116, 150, BOARD_Z0 + 9.4], [116, 140, BOARD_Z0 + 6.8]].map(([x0, x1, z]) => seg([x0, fy + 1, z], [x1, fy + 1, z])).join(""), { tone: "lo", free: true }));
  out.push(k.faceTextSvg(k.sideMatrix([156, fy + 1], BOARD_Z0 + 6.4, P, "left"), "Fasal Clinic", { size: 2.6, tone: "lo" }));
  return out.join("");
}

function road() {
  const plan = { x: -150, y: ROAD.y0, w: 426, d: ROAD.y1 - ROAD.y0, r: 3 };
  const out = [S(k.slabOf(plan, 0, 0.6, P, 3), { tone: "lo", crease: "none", className: "road" })];
  out.push(L([141, 159].map((y) => k.lineOnTop([plan.x, y], [plan.x + plan.w, y], 0.6, P)).join(""), { tone: "faint" }));
  return out.join("");
}

function grass() {
  const blocked = [
    [FIELD.x0 - 6, FIELD.y0 - 6, FIELD.x1 + 6, FIELD.y1 + 6],
    [CH_X0 - 26, CH_Y - 18, CH_X1 + 6, CH_Y + 14],
    [BR_X - 14, CH_Y, BR_X + 14, FIELD.y0],
    [HUT.x - 10, HUT.y - 10, HUT.x + HUT.w + 10, HUT.y + HUT.d + 10],
    [-272, -72, -232, -34],
    [PAD[0] - 18, PAD[1] - 18, PAD[0] + 18, PAD[1] + 18],
    [WX.x - 6, WX.y - 6, WX.x + WX.w + 6, WX.y + WX.d + 6],
    [OFFICE.x - 8, OFFICE.y - 8, OFFICE.x + OFFICE.w + 8, OFFICE.y + OFFICE.d + 22],
    [MANDI.x - 6, MANDI.y - 6, MANDI.x + MANDI.w + 6, MANDI.y + MANDI.d + 8],
    [-154, ROAD.y0 - 4, 280, ROAD.y1 + 4],
    [BOOTH.x - 26, BOOTH.y - 8, BOOTH.x + BOOTH.w + 8, BOOTH.y + BOOTH.d + 8],
    [SQUARE[0] - 40, SQUARE[1] - 40, SQUARE[0] + 40, SQUARE[1] + 40],
    [POLE[0] - 10, POLE[1] - 10, POLE[0] + 10, POLE[1] + 10],
    [NOTICE.x - 6, NOTICE.y - 8, NOTICE.x + NOTICE.w + 6, NOTICE.y + 10],
    ...Object.values(LAMPS).map(([x, y]) => [x - 6, y - 6, x + 6, y + 6]),
  ];
  const free = (x, y) => !blocked.some(([a, b, c, d]) => x > a && x < c && y > b && y < d);
  const blades = [];
  for (let x = BOARD.x + 14; x < BOARD.x + BOARD.w - 14; x += 17) {
    for (let y = BOARD.y + 14; y < BOARD.y + BOARD.d - 14; y += 17) {
      const px = x + (rand() - 0.5) * 12;
      const py = y + (rand() - 0.5) * 12;
      if (!free(px, py) || rand() < 0.35) continue;
      const h = 2.6 + rand() * 2.2;
      for (const lean of [-1.3, 0, 1.1]) blades.push(seg([px, py, 0], [px + lean, py + lean * 0.4, h * (lean ? 0.8 : 1)]));
    }
  }
  return `<g class="grass">${L(blades.join(""), { tone: "green", free: "end" })}</g>`;
}

// ─── Water system and the farmer's hut (orchestrator) ────────────────────────
function water(plan, z = 0) {
  return S(k.slabOf(plan, z, 0.9, P, 2), { tone: "lo", crease: "none", flat: true, className: "water" });
}
function bank(x, y, w, d) {
  return S(k.slabOf({ x, y, w, d, r: 0.8 }, 0, BUND_H, P, 2, 0.3), { tone: "mid", className: "bund" });
}
const flowLine = (name, a, b) => `<g class="flow" data-flow="${name}">${L(seg(a, b), { tone: "lit", flow: true })}</g>`;
export function gateMarkup(which, open) {
  const lift = open * 10;
  if (which === "A") {
    const y = GATE_A_Y;
    const out = [];
    out.push(slab(BR_X - 6, y - 1.2, 12, 2.4, lift, 12, { tone: "mid", className: "gate-plate" }));
    out.push(post(BR_X, y, 0.7, 12 + lift, 22 - 12 - lift + 4, { tone: "mid" }));
    return out.join("");
  }
  const x = GATE_B_X;
  return slab(x - 1.2, CH_Y - 6, 2.4, 12, lift, 12, { tone: "mid", className: "gate-plate" }) + post(x, CH_Y, 0.7, 12 + lift, 22 - 12 - lift + 4, { tone: "mid" });
}
function gateFrame(which) {
  const out = [];
  if (which === "A") {
    const y = GATE_A_Y;
    out.push(slab(BR_X - 11, y - 2, 4, 4, 0, 18, { tone: "mid" }));
    out.push(slab(BR_X + 7, y - 2, 4, 4, 0, 18, { tone: "mid" }));
    out.push(slab(BR_X - 11, y - 2, 22, 4, 18, 3, { tone: "mid" }, 2, 0.3));
    out.push(S(k.cylinder(BR_X, y, 4.4, 22.2, 0.8, P, 24), { tone: "mid" }));
    out.push(L([0, Math.PI / 2].map((a) => k.lineOnTop([BR_X - Math.cos(a) * 4.4, y - Math.sin(a) * 4.4], [BR_X + Math.cos(a) * 4.4, y + Math.sin(a) * 4.4], 23, P)).join(""), { tone: "lo" }));
    return out.join("");
  }
  const x = GATE_B_X;
  out.push(slab(x - 2, CH_Y - 11, 4, 4, 0, 18, { tone: "mid" }));
  out.push(slab(x - 2, CH_Y + 7, 4, 4, 0, 18, { tone: "mid" }));
  out.push(slab(x - 2, CH_Y - 11, 4, 22, 18, 3, { tone: "mid" }, 2, 0.3));
  out.push(S(k.cylinder(x, CH_Y, 4.4, 22.2, 0.8, P, 24), { tone: "mid" }));
  out.push(L([0, Math.PI / 2].map((a) => k.lineOnTop([x - Math.cos(a) * 4.4, CH_Y - Math.sin(a) * 4.4], [x + Math.cos(a) * 4.4, CH_Y + Math.sin(a) * 4.4], 23, P)).join(""), { tone: "lo" }));
  return out.join("");
}
function channel() {
  const out = [];
  const half = 6;
  // Water first, banks over it.
  out.push(water({ x: CH_X0, y: CH_Y - half, w: CH_X1 - CH_X0, d: half * 2, r: 0.5 }));
  out.push(water({ x: BR_X - half, y: CH_Y + half, w: half * 2, d: FIELD.y0 - (CH_Y + half), r: 0.5 }));
  out.push(flowLine("main", [CH_X0 + 2, CH_Y, 0.95], [BR_X - 2, CH_Y, 0.95]));
  out.push(flowLine("field", [BR_X, CH_Y + 2, 0.95], [BR_X, FIELD.y0 + 4, 0.95]));
  out.push(flowLine("bypass", [BR_X + 2, CH_Y, 0.95], [CH_X1 - 2, CH_Y, 0.95]));
  out.push(bank(CH_X0, CH_Y - half - 4, CH_X1 - CH_X0 + 4, 4));
  out.push(slot("gate.B.back"));
  out.push(bank(BR_X - half - 4, CH_Y + half, 4, FIELD.y0 - CH_Y - half));
  out.push(gateFrame("A"), slot("gate.A", gateMarkup("A", 1)));
  out.push(bank(BR_X + half, CH_Y + half, 4, FIELD.y0 - CH_Y - half));
  out.push(bank(CH_X0, CH_Y + half, BR_X - half - 4 - CH_X0, 4));
  out.push(gateFrame("B"), slot("gate.B", gateMarkup("B", 0)));
  out.push(bank(BR_X + half + 4, CH_Y + half, CH_X1 - BR_X - half, 4));
  out.push(slab(CH_X1, CH_Y - half - 4, 4, half * 2 + 8, 0, BUND_H + 1, { tone: "mid" }));
  return out.join("");
}
function pumpHouse() {
  const out = [halo(PUMP, 0, 18, 5)];
  out.push(S(k.slabOf(PUMP, 0, 18, P, 2, 0.6), { tone: "hi", crease: "lo", inner: L(k.sideSeam(PUMP, 4, P, 2), { tone: "faint" }) }));
  out.push(S(k.slabOf(k.insetPlan(PUMP, -1.6), 18, 2.2, P, 2, 0.4), { tone: "mid" }));
  const F = G.frameAlong([PUMP.x + PUMP.w, CH_Y, 6], [1, 0, 0]);
  out.push(S(G.disc(0, 6, 2.2, F, P), { tone: "mid" }));
  out.push(S(G.disc(5, 6.6, 3, F, P), { tone: "mid" }));
  out.push(L(rect3(PUMP.x + 6, PUMP.x + 15, PUMP.y + PUMP.d, 2, 13), { tone: "lo" }));
  return out.join("");
}
function hut() {
  const out = [halo(HUT, 0, 30, 7)];
  out.push(S(k.slabOf(k.insetPlan(HUT, -3), 0, 3, P, 3, 0.6), { tone: "lo" }));
  out.push(S(k.slabOf(HUT, 3, 24, P, 2, 0.4), { tone: "hi", crease: "lo", inner: L(k.sideSeam(HUT, 8, P, 2), { tone: "lo" }) }));
  // Window on the near face, door on the field side with a lamp over it.
  const wy = HUT.y + HUT.d;
  out.push(L(rect3(HUT.x + 12, HUT.x + 26, wy, 12, 21), { tone: "mid" }));
  out.push(L([HUT.x + 16.7, HUT.x + 21.3].map((x) => seg([x, wy, 12], [x, wy, 21])).join(""), { tone: "lo" }));
  const dx = HUT.x + HUT.w;
  out.push(`<g transform="${k.sideMatrix([dx, HUT.y + 30], 21, P, "right")}"><rect class="door" x="0" y="0" width="13" height="18"/></g>`);
  out.push(L(rectX(dx, HUT.y + 17, HUT.y + 30, 3, 21), { tone: "mid" }));
  out.push(S(k.slabOf({ x: dx, y: HUT.y + 22.4, w: 3, d: 1.2, r: 0.3 }, 23.4, 1, P, 2), { tone: "mid", crease: "none" }));
  out.push(`<g class="bulb">${S(G.sphereOf([dx + 3, HUT.y + 23, 22.2], 1.5, P), { tone: "mid" })}</g>`);
  // Thatched gable roof.
  const F = G.frameOf([HUT.x - 5, HUT.y + HUT.d / 2, 27], [1, 0, 0], [0, 1, 0], [0, 0, 1]);
  out.push(S(G.prismOf(F, [[-27, 0], [27, 0], [0, 19]], 0, HUT.w + 10, P), { tone: "mid", className: "thatch" }));
  const thatch = [];
  for (let x = HUT.x - 3; x <= HUT.x + HUT.w + 3; x += 3.4) thatch.push(seg([x, HUT.y + HUT.d / 2, 46], [x, HUT.y + HUT.d / 2 + 27, 27]));
  out.push(L(thatch.join(""), { tone: "lo" }));
  return out.join("");
}
function haystack() {
  const F = G.frameAlong([-252, -52, 0], [0, 0, 1]);
  const profile = [[0, 15], [7, 15, 1], [13, 13, 1], [18, 9.6, 1], [22, 5, 1], [24, 0]];
  return halo({ x: -267, y: -67, w: 30, d: 30, r: 15 }, 0, 6, 6) + `<g class="hay">${S(G.solidOf(profile, F, P), { tone: "hi", crease: "lo" })}</g>` + k.fadedSvg(G.ribsOf(F, 1.2, 18.6, 14.9, 22, P, { fade: [0.1, 0.55], r1: 9.1, seams: true }), { tone: "lo" });
}
function pad() {
  const plan = { x: PAD[0] - 15, y: PAD[1] - 15, w: 30, d: 30, r: 2 };
  const z = 1.2;
  return (
    S(k.slabOf(plan, 0, z, P, 3, 0.4), { tone: "lo" }) +
    L(k.ring(PAD[0], PAD[1], 11, z, P, 40), { tone: "mid" }) +
    L([k.lineOnTop([PAD[0] - 4, PAD[1] - 5], [PAD[0] - 4, PAD[1] + 5], z, P), k.lineOnTop([PAD[0] + 4, PAD[1] - 5], [PAD[0] + 4, PAD[1] + 5], z, P), k.lineOnTop([PAD[0] - 4, PAD[1]], [PAD[0] + 4, PAD[1]], z, P)].join(""), { tone: "hi" })
  );
}

// ─── The paddy field (vision) ────────────────────────────────────────────────
function plotPlan(px, py) {
  const x0 = px ? MIDX + BUND / 2 : FIELD.x0 + BUND;
  const x1 = px ? FIELD.x1 - BUND : MIDX - BUND / 2;
  const y0 = py ? MIDY + BUND / 2 : FIELD.y0 + BUND;
  const y1 = py ? FIELD.y1 - BUND : MIDY - BUND / 2;
  return { x: x0, y: y0, w: x1 - x0, d: y1 - y0, r: 1 };
}
function tufts(plan) {
  const out = [];
  for (let y = plan.y + 5; y < plan.y + plan.d - 3; y += 8.5) {
    for (let x = plan.x + 5; x < plan.x + plan.w - 3; x += 8) {
      const px = x + (rand() - 0.5) * 1.6;
      const py = y + (rand() - 0.5) * 1.2;
      if (Math.hypot(px - SICK_PLANT[0], py - SICK_PLANT[1]) < 5) continue;
      const h = 8 + rand() * 3;
      for (const [dx, dy, f] of [[-2.2, 0.6, 0.85], [-0.6, -1.4, 1], [1, 1.2, 0.95], [2.4, -0.4, 0.8]]) {
        out.push(seg([px, py, 0.9], [px + dx, py + dy, h * f]));
      }
    }
  }
  return out.join("");
}
function plot(px, py) {
  const plan = plotPlan(px, py);
  return water(plan) + `<g class="paddy">${L(tufts(plan), { tone: "green", free: "end" })}</g>`;
}
function sickPlant() {
  const [x, y] = SICK_PLANT;
  const blades = [[-2.6, 0.8, 7.5], [-0.8, -1.8, 9], [1.2, 1.4, 8.4], [2.8, -0.6, 7]].map(([dx, dy, h]) => seg([x, y, 0.9], [x + dx, y + dy, h]));
  const spots = [[-1.6, 0.4, 5.6], [0.6, -1.2, 6.8], [1.8, 0.8, 5.2]].map(([dx, dy, z]) => at([x + dx, y + dy, z]));
  return (
    `<g class="sick" data-part="sick">` +
    L(k.ring(x, y, 6.5, 0.95, P, 32), { tone: "lit", className: "scan-ring" }) +
    L(blades.join(""), { tone: "lit", free: "end" }) +
    `<g class="sick-spots">${D(spots, { size: 0.9, tone: "hi" })}</g></g>`
  );
}
function field() {
  const { x0, x1, y0, y1 } = FIELD;
  const b = (x, y, w, d) => bank(x, y, w, d);
  const inlet = [BR_X - 6, BR_X + 6];
  return [
    b(x0, y0, inlet[0] - x0, BUND),
    b(inlet[1], y0, x1 - inlet[1], BUND),
    b(x0, y0 + BUND, BUND, y1 - y0 - BUND * 2),
    plot(0, 0),
    b(MIDX - BUND / 2, y0 + BUND, BUND, MIDY - BUND / 2 - y0 - BUND),
    b(x0 + BUND, MIDY - BUND / 2, MIDX - BUND / 2 - x0 - BUND, BUND),
    plot(1, 0),
    plot(0, 1),
    b(MIDX - BUND / 2, MIDY - BUND / 2, x1 - BUND - MIDX + BUND / 2, BUND),
    b(MIDX - BUND / 2, MIDY + BUND / 2, BUND, y1 - BUND - MIDY - BUND / 2),
    plot(1, 1),
    sickPlant(),
    b(x1 - BUND, y0 + BUND, BUND, y1 - y0 - BUND * 2),
    b(x0, y1 - BUND, x1 - x0, BUND),
  ].join("");
}

// ─── Weather station, KVK office and mandi stall (knowledge) ─────────────────
export function cupsMarkup(angle) {
  const hub = [MAST[0], MAST[1], 118];
  const parts = [];
  for (let i = 0; i < 3; i++) {
    const a = angle + (i * Math.PI * 2) / 3;
    const tip = [hub[0] + Math.cos(a) * 8.5, hub[1] + Math.sin(a) * 8.5, hub[2]];
    parts.push({ d: depth(tip), svg: L(seg(hub, tip), { tone: "mid" }) + S(G.sphereOf(tip, 2.2, P), { tone: "mid" }) });
  }
  parts.push({ d: depth(hub) + 0.01, svg: S(k.cylinder(hub[0], hub[1], 1.9, hub[2] - 1.4, 2.8, P, 18), { tone: "mid" }) });
  return parts.sort((a, b) => a.d - b.d).map((p) => p.svg).join("");
}
export function vaneMarkup(angle) {
  const c = [MAST[0], MAST[1], 104];
  const dir = [Math.cos(angle), Math.sin(angle)];
  const tail = [c[0] - dir[0] * 9, c[1] - dir[1] * 9];
  const tip = [c[0] + dir[0] * 9, c[1] + dir[1] * 9];
  const side = [-dir[1] * 3, dir[0] * 3];
  return (
    L(k.segment([tail[0], tail[1], c[2]], [tip[0], tip[1], c[2]], P), { tone: "mid" }) +
    `<path class="vane" d="${k.pathOf([at([tail[0] + side[0], tail[1] + side[1], c[2]]), at([tail[0] - dir[0] * 4, tail[1] - dir[1] * 4, c[2]]), at([tail[0] - side[0], tail[1] - side[1], c[2]])], true)}"/>` +
    S(G.sphereOf([tip[0], tip[1], c[2]], 1.2, P), { tone: "hi" })
  );
}
function weatherStation() {
  const out = [];
  out.push(S(k.slabOf(WX, 0, 1.2, P, 3, 0.4), { tone: "lo" }));
  // Fence: posts and two wires, far sides first.
  const fp = [];
  const step = 13;
  for (let x = WX.x + 2; x <= WX.x + WX.w - 2; x += step) fp.push([x, WX.y + 2], [x, WX.y + WX.d - 2]);
  for (let y = WX.y + 2 + step; y < WX.y + WX.d - 2; y += step) fp.push([WX.x + 2, y], [WX.x + WX.w - 2, y]);
  const fence = fp.sort((a, b) => depth([...a, 0]) - depth([...b, 0]));
  const corners = [[WX.x + 2, WX.y + 2], [WX.x + WX.w - 2, WX.y + 2], [WX.x + WX.w - 2, WX.y + WX.d - 2], [WX.x + 2, WX.y + WX.d - 2]];
  const wires = [];
  for (const z of [4.5, 8.5]) for (let i = 0; i < 4; i++) wires.push(seg([...corners[i], z], [...corners[(i + 1) % 4], z]));
  out.push(L(wires.slice(0, 2).concat(wires.slice(4, 6)).join(""), { tone: "lo" }));
  out.push(fence.map(([x, y]) => post(x, y, 0.8, 1.2, 9.6, { tone: "mid" })).join(""));
  // Stevenson screen on legs.
  const box = { x: WX.x + 10, y: WX.y + 10, w: 20, d: 18, r: 1.2 };
  for (const [x, y] of k.corners(box, 2).sort((a, b) => depth([...a, 0]) - depth([...b, 0]))) out.push(post(x, y, 0.9, 1.2, 8, { tone: "mid" }));
  const louvres = [12, 15, 18, 21, 24].map((z) => k.sideSeam(box, z, P, 2)).join("");
  out.push(S(k.slabOf(box, 9.2, 17, P, 2, 0.4), { tone: "hi", crease: "lo", inner: L(louvres, { tone: "faint" }) }));
  out.push(S(k.slabOf(k.insetPlan(box, -1.8), 26.2, 2, P, 2, 0.4), { tone: "mid" }));
  // Rain gauge.
  const rg = [WX.x + 50, WX.y + 44];
  out.push(S(k.cylinder(rg[0], rg[1], 4.6, 1.2, 15, P, 28, 0.4), { tone: "hi", crease: "lo", inner: L([5, 9, 13].map((z) => k.sideArc(rg[0], rg[1], 4.6, z, P, 18)).join(""), { tone: "faint" }) }));
  out.push(S(k.cylinder(rg[0], rg[1], 5.8, 16.2, 2, P, 30, 0.3), { tone: "mid" }));
  out.push(L(k.ring(rg[0], rg[1], 4.2, 18.2, P, 28), { tone: "lo" }));
  // Mast with vane and anemometer.
  out.push(S(k.cylinder(MAST[0], MAST[1], 3.4, 1.2, 1.6, P, 20), { tone: "mid" }));
  out.push(post(MAST[0], MAST[1], 1.5, 2.8, 116.6 - 2.8, { tone: "mid", inner: L([40, 80].map((z) => k.sideArc(MAST[0], MAST[1], 1.5, z, P, 10)).join(""), { tone: "faint" }) }));
  out.push(slot("wx.vane", vaneMarkup(0.6)));
  out.push(slot("wx.cups", cupsMarkup(0.3)));
  const fence2 = wires.slice(2, 4).concat(wires.slice(6, 8));
  out.push(L(fence2.join(""), { tone: "lo" }));
  return out.join("");
}
function office() {
  const out = [halo(OFFICE, 0, 32, 7)];
  out.push(S(k.slabOf(k.insetPlan(OFFICE, -2), 0, 2, P, 2, 0.4), { tone: "lo" }));
  out.push(S(k.slabOf(OFFICE, 2, 28, P, 2, 0.4), { tone: "hi", crease: "lo", inner: L(k.sideSeam(OFFICE, 7, P, 2), { tone: "faint" }) }));
  // Windows on the field-facing side light up while records are read.
  const wx = OFFICE.x + OFFICE.w;
  const win = (y0) => `<g transform="${k.sideMatrix([wx, OFFICE.y + OFFICE.d], 22, P, "right")}"><rect class="window" x="${y0}" y="0" width="11" height="10" rx="0.6"/><path class="iso-line" data-tone="lo" d="M${y0 + 5.5} 0V10"/></g>`;
  out.push(`<g class="office-windows">${win(6)}${win(24)}</g>`);
  const dy = OFFICE.y + OFFICE.d;
  out.push(`<g transform="${k.sideMatrix([OFFICE.x + 18, dy], 21, P, "left")}"><rect class="door" x="0" y="0" width="13" height="19"/><path class="iso-line" data-tone="lo" d="M6.5 0V19"/></g>`);
  out.push(S(k.slabOf({ x: OFFICE.x + 16, y: dy, w: 17, d: 2, r: 0.4 }, 21.6, 1.2, P, 2), { tone: "mid", crease: "none" }));
  // Roof with parapet and a water tank.
  const roof = k.insetPlan(OFFICE, -1.4);
  out.push(S(k.slabOf(roof, 30, 1.8, P, 2, 0.4), { tone: "mid" }));
  out.push(L(k.planOutline(k.insetPlan(roof, 2.2), 31.8, P, 2), { tone: "lo" }));
  out.push(S(k.cylinder(OFFICE.x + 14, OFFICE.y + 12, 6.2, 31.8, 9.5, P, 32, 0.4), { tone: "mid", className: "tank", inner: L(k.sideArc(OFFICE.x + 14, OFFICE.y + 12, 6.2, 36, P, 20), { tone: "lo" }) }));
  out.push(L(k.ring(OFFICE.x + 14, OFFICE.y + 12, 2.6, 41.3, P, 20), { tone: "lo" }));
  // Signboard.
  const sy = OFFICE.y + OFFICE.d + 12;
  for (const x of [OFFICE.x + 8, OFFICE.x + 36]) out.push(post(x, sy - 0.8, 0.8, 0, 22, { tone: "mid" }));
  out.push(S(k.slabOf({ x: OFFICE.x + 5, y: sy - 2.4, w: 34, d: 1.6, r: 0.4 }, 13, 11, P, 2, 0.3), { tone: "mid", crease: "none" }));
  out.push(k.faceTextSvg(k.sideMatrix([OFFICE.x + 8, sy - 0.8], 21.2, P, "left"), "KVK", { size: 4.4, tone: "hi" }));
  out.push(L([[OFFICE.x + 21, OFFICE.x + 35, 19.6], [OFFICE.x + 21, OFFICE.x + 31, 16.6]].map(([a, b, z]) => seg([a, sy - 0.8, z], [b, sy - 0.8, z])).join(""), { tone: "lo", free: true }));
  return out.join("");
}
export function beamMarkup(tilt) {
  // A beam balance in the plane of the counter front; local x right, y down.
  const t = Math.max(-0.22, Math.min(0.22, tilt));
  const c = Math.cos(t);
  const s = Math.sin(t);
  const arm = 9;
  const ends = [[-arm * c, -arm * s], [arm * c, arm * s]];
  const pan = ([x, y]) => `M${(x - 3.6).toFixed(2)} ${(y + 7).toFixed(2)}Q${x.toFixed(2)} ${(y + 9.4).toFixed(2)} ${(x + 3.6).toFixed(2)} ${(y + 7).toFixed(2)}ZM${x.toFixed(2)} ${y.toFixed(2)}L${(x - 3.6).toFixed(2)} ${(y + 7).toFixed(2)}M${x.toFixed(2)} ${y.toFixed(2)}L${(x + 3.6).toFixed(2)} ${(y + 7).toFixed(2)}`;
  return (
    `<path class="iso-line" data-tone="mid" d="M0 -2V14"/>` +
    `<path class="iso-line" data-tone="hi" d="M${ends[0][0].toFixed(2)} ${ends[0][1].toFixed(2)}L${ends[1][0].toFixed(2)} ${ends[1][1].toFixed(2)}"/>` +
    `<path class="iso-line pan" data-tone="mid" d="${pan(ends[0])}${pan(ends[1])}"/>` +
    `<circle class="beam-hub" cx="0" cy="0" r="1"/>`
  );
}
function mandi() {
  const out = [halo(MANDI, 0, 4, 5)];
  out.push(S(k.slabOf(MANDI, 0, 2, P, 2, 0.4), { tone: "lo" }));
  const postsAt = [[MANDI.x + 3, MANDI.y + 3, 30], [MANDI.x + MANDI.w - 3, MANDI.y + 3, 30], [MANDI.x + 3, MANDI.y + MANDI.d - 3, 24], [MANDI.x + MANDI.w - 3, MANDI.y + MANDI.d - 3, 24]];
  const backPosts = postsAt.slice(0, 2);
  const frontPosts = postsAt.slice(2);
  out.push(backPosts.map(([x, y, h]) => post(x, y, 1.1, 2, h - 2, { tone: "mid" })).join(""));
  // Counter with crates of produce, and the beam balance.
  const counter = { x: MANDI.x + 4, y: MANDI.y + MANDI.d - 13, w: MANDI.w - 8, d: 9, r: 0.6 };
  out.push(S(k.slabOf(counter, 2, 10, P, 2, 0.4), { tone: "mid", inner: L(k.sideSeam(counter, 6, P, 2), { tone: "faint" }) }));
  const crates = [[counter.x + 2, "tomato"], [counter.x + 16, "onion"], [counter.x + 30, "chilli"]];
  for (const [x, kind] of crates) {
    const plan = { x, y: counter.y + 1, w: 12, d: 7, r: 0.4 };
    out.push(S(k.slabOf(plan, 12, 3.4, P, 2), { tone: "lo" }));
    const dots = [];
    for (let i = 0; i < 7; i++) dots.push(at([x + 2 + (i % 4) * 2.7 + (i > 3 ? 1.3 : 0), counter.y + 3 + (i > 3 ? 2.6 : 0), 15.6]));
    out.push(`<g class="produce" data-kind="${kind}">${D(dots, { size: 1.1, tone: "hi" })}</g>`);
  }
  const bx = counter.x + counter.w - 6;
  const by = counter.y + counter.d;
  out.push(`<g class="balance" transform="${k.sideMatrix([bx, by + 0.4], 27, P, "left")}">${slot("mandi.beam", beamMarkup(0.12))}</g>`);
  out.push(frontPosts.map(([x, y, h]) => post(x, y, 1.1, 2, h - 2, { tone: "mid" })).join(""));
  // Striped awning sloping toward the front.
  const F = G.frameOf([MANDI.x - 3, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]);
  const yb = MANDI.y - 3;
  const yf = MANDI.y + MANDI.d + 3;
  out.push(S(G.prismOf(F, [[yb, 31], [yf, 24.6], [yf, 23.8], [yb, 30.2]], 0, MANDI.w + 6, P), { tone: "mid", className: "awning" }));
  const bands = [];
  const span = MANDI.w + 6;
  for (let i = 0; i < 8; i += 2) {
    const xa = MANDI.x - 3 + (i * span) / 8;
    const xb = MANDI.x - 3 + ((i + 1) * span) / 8;
    bands.push(k.pathOf([at([xa, yb, 31]), at([xb, yb, 31]), at([xb, yf, 24.6]), at([xa, yf, 24.6])], true));
  }
  out.push(`<path class="awning-band" d="${bands.join("")}"/>`);
  return out.join("");
}

// ─── Checkpost on the farm road (compliance) ─────────────────────────────────
export function barrierMarkup(phi) {
  const dir = [0, Math.cos(phi), Math.sin(phi)];
  const F = G.frameAlong(PIVOT, dir);
  const parts = [S(G.disc(-9, -3, 3.4, F, P), { tone: "mid" })];
  const n = 6;
  const len = 50;
  for (let i = 0; i < n; i++) {
    const s0 = 2.6 + (i * (len - 2.6)) / n;
    const s1 = 2.6 + ((i + 1) * (len - 2.6)) / n;
    parts.push(S(G.disc(s0, s1, 1.5, F, P), { tone: "mid", crease: "none", className: i % 2 ? "stripe" : "stripe-red" }));
  }
  parts.push(S(G.disc(-1.6, 1.6, 2.8, G.frameAlong(PIVOT, [1, 0, 0]), P), { tone: "mid" }));
  return parts.join("");
}
export function cartMarkup(roll, banned = false) {
  // Built at the cart's home on the road; the live code translates it along x.
  const [cx, cy] = CART_AT;
  const wheel = (y) => {
    const F = G.frameOf([cx, y, 8], [0, 1, 0], [1, 0, 0], [0, 0, 1]);
    return S(G.disc(-1, 1, 8, F, P), { tone: "mid" }) + L(G.spokesOf(F, 1, 1.8, 8, 8, P, { phase: roll }), { tone: "lo" }) + S(G.disc(1, 2.2, 1.8, F, P), { tone: "mid" });
  };
  const out = [wheel(cy - 15)];
  const deck = { x: cx - 20, y: cy - 13, w: 40, d: 26, r: 1 };
  out.push(S(k.slabOf(deck, 9, 2, P, 2, 0.4), { tone: "mid" }));
  out.push(S(k.slabOf({ x: cx - 20, y: cy - 13, w: 40, d: 1.4, r: 0.4 }, 11, 3, P, 2), { tone: "mid", crease: "none" }));
  const drums = [[cx - 9, cy - 4, 0], [cx + 4, cy - 4, 1], [cx - 2, cy + 6, 2]].sort((a, b) => depth([a[0], a[1], 0]) - depth([b[0], b[1], 0]));
  for (const [x, y, i] of drums) {
    out.push(`<g class="drum"${i === 1 ? ` data-banned=""${banned ? ' data-on=""' : ""}` : ""}>${S(k.cylinder(x, y, 4.6, 11, 11, P, 28, 0.4), { tone: "hi", crease: "lo", inner: L([14, 18].map((z) => k.sideArc(x, y, 4.6, z, P, 18)).join(""), { tone: "faint" }) })}${S(k.cylinder(x + 2, y - 1, 1.3, 22, 1.2, P, 14), { tone: "mid", className: "drum-cap" })}</g>`);
  }
  out.push(S(k.slabOf({ x: cx - 20, y: cy + 11.6, w: 40, d: 1.4, r: 0.4 }, 11, 3, P, 2), { tone: "mid", crease: "none" }));
  for (const y of [cy - 9, cy + 7.6]) out.push(S(k.slabOf({ x: cx + 20, y, w: 15, d: 1.4, r: 0.4 }, 10, 1.2, P, 2), { tone: "mid", crease: "none" }));
  out.push(wheel(cy + 15));
  return out.join("");
}
function checkpost() {
  const out = [halo(BOOTH, 0, 27, 6)];
  out.push(S(k.slabOf(BOOTH, 0, 24, P, 2, 0.4), { tone: "hi", crease: "lo", inner: L(k.sideSeam(BOOTH, 5, P, 2), { tone: "faint" }) }));
  const fy = BOOTH.y + BOOTH.d;
  out.push(`<g transform="${k.sideMatrix([BOOTH.x + 4, fy], 19, P, "left")}"><rect class="window" x="0" y="0" width="12" height="8" rx="0.6"/><circle class="signal" data-signal="stop" cx="17" cy="2" r="1.6"/><circle class="signal" data-signal="go" cx="17" cy="6.4" r="1.6"/></g>`);
  out.push(L(rectX(BOOTH.x + BOOTH.w, BOOTH.y + 4, BOOTH.y + 15, 0, 17), { tone: "mid" }));
  out.push(S(k.slabOf(k.insetPlan(BOOTH, -3), 24, 2.4, P, 2, 0.5), { tone: "mid" }));
  // Barrier: pivot post, arm and the rest post across the road.
  out.push(S(k.slabOf({ x: PIVOT[0] - 3, y: PIVOT[1] - 3, w: 6, d: 6, r: 0.8 }, 0, 17, P, 2, 0.4), { tone: "mid" }));
  out.push(slot("barrier", barrierMarkup(0)));
  return out.join("");
}

// ─── Village square with the loudspeaker and noticeboard (output) ────────────
const hornRadius = (s) => (s < 6 ? 3.2 : 1.7 + 5.6 * Math.pow((s - 6) / 13, 2.2));
const hornSlope = (s) => (s < 6 ? 0 : (5.6 * 2.2 * Math.pow((s - 6) / 13, 1.2)) / 13);
const HORNS = [G.unit3([-0.35, 0.92, -0.18]), G.unit3([0.92, 0.35, -0.18])];
const hornFrame = (axis) => G.frameAlong([POLE[0] + axis[0] * 2.2, POLE[1] + axis[1] * 2.2, 100], axis);
function horn(axis) {
  const F = hornFrame(axis);
  const prof = [];
  for (let i = 1; i <= 20; i++) {
    const s = 6 + (i / 20) * 13;
    prof.push([s, hornRadius(s), 1]);
  }
  return (
    `<g class="horn">${S(G.solidOf([[0, 3.2], [6, 3.2], [6, 1.7], ...prof], F, P, { smooth: { slope: hornSlope } }), { tone: "hi", crease: "lo" })}</g>` +
    `<path class="horn-mouth" d="${G.circleOf(F, 19, hornRadius(19) - 0.7, P)}"/>`
  );
}
export function soundMarkup(phase) {
  const out = [];
  for (const axis of HORNS) {
    const F = hornFrame(axis);
    for (let i = 0; i < 3; i++) {
      const t = (phase + i / 3) % 1;
      const s = 21 + t * 13;
      const r = hornRadius(19) + 0.8 + t * 7;
      const alpha = Math.sin(Math.PI * t).toFixed(3);
      out.push(`<path class="sound" style="opacity:${alpha}" d="${G.arcOf(F, s, r, P, { least: -1 })}"/>`);
    }
  }
  return out.join("");
}
export function noticeMarkup(on) {
  if (!on) return "";
  return `<g transform="${k.sideMatrix([NOTICE.x + 12, NOTICE.y + NOTICE.d + 0.05], 33.6, P, "left")}"><rect class="notice-slip" x="0" y="0" width="14" height="16" rx="0.4"/><path class="iso-line" data-tone="lo" data-free="" d="M2.4 4.2H11.6M2.4 7H10M2.4 9.8H11.6M2.4 12.6H8"/><circle class="pin" cx="7" cy="1.4" r="0.8"/></g>`;
}
function square() {
  const out = [halo({ x: SQUARE[0] - 34, y: SQUARE[1] - 34, w: 68, d: 68, r: 34 }, 0, 6, 6)];
  out.push(S(k.cylinder(SQUARE[0], SQUARE[1], 34, 0, 5, P, 72, 0.6), { tone: "mid", inner: L(k.sideArc(SQUARE[0], SQUARE[1], 34, 2.5, P, 48), { tone: "faint" }) }));
  out.push(S(k.cylinder(SQUARE[0], SQUARE[1], 27, 5, 4, P, 64, 0.5), { tone: "mid" }));
  out.push(post(SQUARE[0], SQUARE[1], 4, 9, 42, { tone: "mid", inner: L([20, 32].map((z) => k.sideArc(SQUARE[0], SQUARE[1], 4, z, P, 16)).join(""), { tone: "faint" }) }));
  const blobs = [[-10, -8, 60, 17], [11, -6, 62, 15], [-2, 11, 57, 15], [-5, -1, 75, 15], [9, 9, 70, 13], [-14, 6, 68, 12]]
    .map(([dx, dy, z, r]) => [SQUARE[0] + dx, SQUARE[1] + dy, z, r])
    .sort((a, b) => depth(a) - depth(b));
  out.push(`<g class="canopy">${blobs.map(([x, y, z, r]) => S(G.sphereOf([x, y, z], r, P), { tone: "mid" })).join("")}</g>`);
  return out.join("");
}
function loudspeaker() {
  const out = [S(k.cylinder(POLE[0], POLE[1], 4, 0, 2, P, 24, 0.4), { tone: "lo" })];
  out.push(post(POLE[0], POLE[1], 1.5, 2, 102, { tone: "mid", inner: L([36, 76].map((z) => k.sideArc(POLE[0], POLE[1], 1.7, z, P, 10)).join(""), { tone: "faint" }) }));
  out.push(S(k.slabOf({ x: POLE[0] - 3, y: POLE[1] + 1.5, w: 6, d: 4, r: 0.6 }, 52, 9, P, 2, 0.3), { tone: "mid" }));
  out.push(S(k.slabOf({ x: POLE[0] - 3.4, y: POLE[1] - 3.4, w: 6.8, d: 6.8, r: 1 }, 96, 7, P, 2, 0.3), { tone: "mid" }));
  const sorted = [...HORNS].sort((a, b) => depth(a) - depth(b));
  out.push(sorted.map(horn).join(""));
  out.push(slot("sound"));
  return out.join("");
}
function noticeboard() {
  const out = [];
  for (const x of [NOTICE.x + 3, NOTICE.x + NOTICE.w - 3]) out.push(post(x, NOTICE.y + 1.2, 1.1, 0, 38, { tone: "mid" }));
  out.push(S(k.slabOf(NOTICE, 14, 24, P, 2, 0.4), { tone: "mid" }));
  out.push(L(rect3(NOTICE.x + 2, NOTICE.x + NOTICE.w - 2, NOTICE.y + NOTICE.d, 16, 36), { tone: "lo" }));
  out.push(`<g transform="${k.sideMatrix([NOTICE.x + 3.5, NOTICE.y + NOTICE.d + 0.05], 34.6, P, "left")}"><rect class="notice-old" x="0" y="0" width="7" height="9" rx="0.3"/><path class="iso-line" data-tone="faint" data-free="" d="M1.4 3H5.6M1.4 5.4H4.6"/></g>`);
  out.push(slot("notice", noticeMarkup(false)));
  return out.join("");
}


function well() {
  const [x, y] = [-236, 30];
  const out = [halo({ x: x - 12, y: y - 12, w: 24, d: 24, r: 12 }, 0, 4, 4)];
  out.push(S(k.cylinder(x, y, 10, 0, 9, P, 40, 0.6), { tone: "hi", crease: "lo", inner: L([3, 6].map((z) => k.sideArc(x, y, 10, z, P, 24)).join(""), { tone: "faint" }) }));
  out.push(`<path class="well-water" d="${k.ring(x, y, 7.6, 9, P, 36)}"/>`);
  out.push(L(k.ring(x, y, 7.6, 9, P, 36), { tone: "lo" }));
  for (const dx of [-9, 9]) out.push(post(x + dx, y, 0.9, 9, 16, { tone: "mid" }));
  const F = G.frameAlong([x - 9, y, 23], [1, 0, 0]);
  out.push(S(G.disc(0, 18, 0.9, F, P), { tone: "mid", crease: "none" }));
  out.push(S(G.disc(7.4, 10.6, 2.6, F, P), { tone: "mid" }));
  out.push(L(seg([x, y, 20.4], [x, y, 12]), { tone: "lo" }));
  out.push(S(k.cylinder(x, y, 1.8, 10, 2.6, P, 16), { tone: "mid" }));
  return out.join("");
}
function smallTree(x, y, h, r) {
  const out = [halo({ x: x - r, y: y - r, w: r * 2, d: r * 2, r }, 0, 2, 5)];
  out.push(post(x, y, 1.8, 0, h, { tone: "mid" }));
  const blobs = [[-r * 0.45, -r * 0.2, h + r * 0.55, r * 0.75], [r * 0.4, -r * 0.1, h + r * 0.6, r * 0.7], [0, r * 0.4, h + r * 0.45, r * 0.7], [0, 0, h + r * 1.15, r * 0.7]]
    .map(([dx, dy, z, rr]) => [x + dx, y + dy, z, rr])
    .sort((a, b) => depth(a) - depth(b));
  out.push(`<g class="canopy">${blobs.map(([bx, by, z, rr]) => S(G.sphereOf([bx, by, z], rr, P), { tone: "mid" })).join("")}</g>`);
  return out.join("");
}
function shrubs() {
  const out = [];
  for (const [x, y, r] of [[-120, 180, 4.6], [-60, 182, 4], [10, 181, 5], [70, 183, 4.2], [-262, 186, 4.4], [258, -110, 4.6], [262, 40, 4]]) {
    out.push(`<g class="canopy">${S(G.sphereOf([x, y, r * 0.8], r, P), { tone: "mid" })}</g>`);
  }
  return out.join("");
}

// ─── Station lamps and the drone ─────────────────────────────────────────────
function lamp(key) {
  const [x, y] = LAMPS[key];
  return `<g data-lamp="${key}" data-state="idle">${S(k.cylinder(x, y, 2.6, 0, 1.4, P, 18), { tone: "lo" })}${post(x, y, 0.7, 1.4, 10.4, { tone: "mid" })}<g class="lamp-head">${S(G.sphereOf([x, y, 13.6], 2.6, P), { tone: "mid" })}</g></g>`;
}
export function propsMarkup(spin) {
  const rotors = [[-13, -13], [13, -13], [-13, 13], [13, 13]];
  return rotors
    .map(([x, y], i) => {
      const a = spin * (i % 2 ? -1 : 1) + i;
      const c = Math.cos(a) * 6.4;
      const s = Math.sin(a) * 6.4;
      return k.lineOnTop([x - c, y - s], [x + c, y + s], 7.6, P);
    })
    .join("");
}
function drone() {
  const arm = ([x, y]) => {
    const n = [-y, x];
    const len = Math.hypot(...n) || 1;
    const w = 1.2;
    const ring = [[n[0] / len * w, n[1] / len * w], [x + n[0] / len * w, y + n[1] / len * w], [x - n[0] / len * w, y - n[1] / len * w], [-n[0] / len * w, -n[1] / len * w]];
    return S(k.extrude(ring, 4.2, 1.2, P), { tone: "mid", crease: "none" });
  };
  const head = ([x, y]) => S(k.cylinder(x, y, 1.8, 5.4, 1.6, P, 16), { tone: "mid" }) + `<path class="prop-disc" d="${k.ring(x, y, 7, 7.4, P, 32)}"/>`;
  const rotors = [[-13, -13], [13, -13], [-13, 13], [13, 13]];
  const order = [...rotors].sort((a, b) => depth([...a, 0]) - depth([...b, 0]));
  const out = [];
  out.push(S(k.slabOf({ x: -9, y: -7.2, w: 18, d: 1.6, r: 0.6 }, -4, 1, P, 2), { tone: "mid", crease: "none" }));
  for (const [x, y] of [[-5, -6.4], [5, -6.4]]) out.push(post(x, y, 0.55, -3, 5.2, { tone: "mid" }));
  out.push(S(G.sphereOf([0, 4.6, 0.8], 2.4, P), { tone: "mid" }));
  for (const r of order.slice(0, 3)) out.push(arm(r), head(r));
  out.push(S(k.slabOf({ x: -7.5, y: -7.5, w: 15, d: 15, r: 3.5 }, 1.8, 4.4, P, 5, 0.6), { tone: "hi", className: "drone-body" }));
  out.push(L(k.planOutline({ x: -4.5, y: -4.5, w: 9, d: 9, r: 2 }, 6.2, P, 4), { tone: "faint" }));
  out.push(D([at([0, -5.6, 6.2])], { size: 0.8, tone: "hi" }));
  for (const [x, y] of [[-5, 6.4], [5, 6.4]]) out.push(post(x, y, 0.55, -3, 5.2, { tone: "mid" }));
  out.push(S(k.slabOf({ x: -9, y: 5.6, w: 18, d: 1.6, r: 0.6 }, -4, 1, P, 2), { tone: "mid", crease: "none" }));
  for (const r of order.slice(3)) out.push(arm(r), head(r));
  out.push(`<g data-slot="drone.props">${L(propsMarkup(0), { tone: "hi" })}</g>`);
  return out.join("");
}
export function droneShadowPath() {
  return k.haloOf({ x: -15, y: -15, w: 30, d: 30, r: 13 }, 0, 0.1, P);
}
export function scanMarkup(dronePos, target, strength) {
  if (strength < 0.01) return "";
  const r = 9 + 6 * strength;
  const ring = k.circleRing(target[0], target[1], r, 40).map(([x, y]) => at([x, y, 1]));
  const apex = at([dronePos[0], dronePos[1] + 6.4, dronePos[2] - 2.2]);
  let left = ring[0];
  let right = ring[0];
  for (const p of ring) {
    if (p[0] < left[0]) left = p;
    if (p[0] > right[0]) right = p;
  }
  const pool = k.ring(target[0], target[1], r, 1, P, 40);
  return (
    `<path class="scan-cone" style="opacity:${(0.85 * strength).toFixed(3)}" d="${k.pathOf([apex, left, [ (left[0] + right[0]) / 2, Math.max(left[1], right[1]) + 3 ], right], true)}"/>` +
    `<path class="scan-edge" style="opacity:${(0.8 * strength).toFixed(3)}" d="${k.pathOf([left, apex, right])}"/>` +
    `<path class="scan-pool" style="opacity:${strength.toFixed(3)}" d="${pool}"/>`
  );
}

// ─── Assembly ────────────────────────────────────────────────────────────────
export function buildFarm() {
  const fit = [
    ...k.boxCorners(BOARD, BOARD_Z0 - 6, 0),
    [MAST[0], MAST[1], 124],
    [POLE[0], POLE[1], 108],
    [SQUARE[0], SQUARE[1], 92],
    [HUT.x, HUT.y + HUT.d / 2, 48],
    [STATIONS.knowledge.hover[0], STATIONS.knowledge.hover[1], 92],
  ];
  P = k.fitProjection(fit, WIDTH, HEIGHT, { pad: 22, azimuth: AZIMUTH, elevation: ELEVATION });
  seed = 7;
  items.length = 0;
  put([PUMP.x + PUMP.w / 2, PUMP.y + PUMP.d / 2, 0], pumpHouse());
  put([HUT.x + HUT.w / 2, HUT.y + HUT.d / 2, 0], hut());
  put([-252, -52, 0], haystack());
  put([WX.x + WX.w / 2, WX.y + WX.d / 2, 0], weatherStation());
  put([OFFICE.x + OFFICE.w / 2, OFFICE.y + OFFICE.d / 2, 0], office());
  put([MANDI.x + MANDI.w / 2, MANDI.y + MANDI.d / 2, 0], mandi());
  put([BOOTH.x + BOOTH.w / 2, BOOTH.y + BOOTH.d / 2, 0], checkpost());
  put([SQUARE[0], SQUARE[1], 0], square());
  put([POLE[0], POLE[1], 0], loudspeaker(), 2);
  put([NOTICE.x + NOTICE.w / 2, NOTICE.y, 0], noticeboard());
  for (const key of Object.keys(LAMPS)) put([...LAMPS[key], 0], lamp(key));
  put([-236, 30, 0], well());
  put([-262, -150, 0], smallTree(-262, -150, 26, 14), -4);
  put([96, -190, 0], smallTree(96, -190, 22, 11));
  put([-40, 186, 0], shrubs(), -30);
  const tall = items.sort((a, b) => a.d - b.d).map((i) => i.svg).join("");
  const ground = [board(), grass(), road(), channel(), pad(), field()].join("");
  const shadow = `<g data-move="drone-shadow" transform="${k.translateAlong(P, [DRONE_HOME[0], DRONE_HOME[1], 0])}"><path class="iso-halo drone-shadow" d="${droneShadowPath()}"/></g>`;
  const cart = `<g data-move="cart">${slot("cart", cartMarkup(0))}</g>`;
  const rest = post(PIVOT[0], 176, 1.4, 0, 12.6, { tone: "mid" }) + S(k.slabOf({ x: PIVOT[0] - 2.6, y: 174.6, w: 5.2, d: 2.8, r: 0.6 }, 12.6, 2.4, P, 2), { tone: "mid" });
  const scan = slot("scan");
  const drn = `<g data-move="drone" transform="${k.translateAlong(P, DRONE_HOME)}">${drone()}</g>`;
  const svg = k.figureSvg({
    width: WIDTH,
    height: HEIGHT,
    label:
      "A model farm on a board. A drone carries the farmer's request from the hut and the irrigation gates, over the paddy field to scan the sick plant, past the weather mast, the KVK office and the mandi stall, through the checkpost that stops banned pesticides, to the village square where the loudspeaker announces the advice.",
    body: [ground, shadow, tall, cart, rest, scan, drn],
  });
  return { svg, P, width: WIDTH, height: HEIGHT };
}

export const moveBy = (d) => k.translateAlong(P, d);
export const origin = () => k.iso([0, 0, 0], P);
export const project = (p) => k.iso(p, P);
export const depthAt = (p) => k.depthOf(p, P);
