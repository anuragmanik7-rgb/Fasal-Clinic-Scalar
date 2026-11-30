type V3 = [number, number, number];

export const WIDTH: number;
export const HEIGHT: number;
export const BARRIER_UP: number;
export const CART_TRAVEL: number;
export const STATIONS: Record<"orchestrator" | "vision" | "knowledge" | "compliance" | "output", { hover: V3; look: V3 }>;
export const DRONE_HOME: V3;
export const SICK_PLANT: [number, number];

export function buildFarm(): { svg: string; width: number; height: number; P: unknown };
export function gateMarkup(which: "A" | "B", open: number): string;
export function barrierMarkup(phi: number): string;
export function cartMarkup(roll: number, banned?: boolean): string;
export function cupsMarkup(angle: number): string;
export function vaneMarkup(angle: number): string;
export function beamMarkup(tilt: number): string;
export function soundMarkup(phase: number): string;
export function noticeMarkup(on: boolean): string;
export function propsMarkup(spin: number): string;
export function scanMarkup(dronePos: V3, target: [number, number], strength: number): string;
export function moveBy(d: V3): string;
export function origin(): [number, number];
export function project(p: V3): [number, number];
export function depthAt(p: V3): number;
