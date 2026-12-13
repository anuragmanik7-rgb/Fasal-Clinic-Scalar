// Six sections on hash routes: #/ask (default: speak and hear the answer), #/check, #/weather, #/market, #/loss, #/help.
// Each tab is a plain link, so back, forward and shared links all work.
import { useEffect, useState } from "react";

export const SECTIONS = ["ask", "check", "weather", "market", "loss", "help", "why", "samples", "phone", "whatsapp", "plans"] as const;
export type Section = (typeof SECTIONS)[number];

export function sectionFromHash(hash: string): Section {
  const m = /^#\/([a-z]+)/.exec(hash);
  return m && (SECTIONS as readonly string[]).includes(m[1]) ? (m[1] as Section) : "ask";
}

export const hrefFor = (s: Section) => `#/${s}`;

/** Where each section was scrolled when the farmer left it, read before the next section replaces it. */
export const scrollMemo: Partial<Record<Section, number>> = {};

export function useSection(): Section {
  const [s, setS] = useState(() => sectionFromHash(location.hash));
  useEffect(() => {
    let cur = sectionFromHash(location.hash);
    const on = () => {
      const next = sectionFromHash(location.hash);
      if (next !== cur) scrollMemo[cur] = window.scrollY; // still the old page: nothing has re-rendered yet
      cur = next;
      setS(next);
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return s;
}

export function go(s: Section): void {
  if (sectionFromHash(location.hash) !== s || !location.hash) location.hash = hrefFor(s);
}
