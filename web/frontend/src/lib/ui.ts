import { createContext, useContext } from "react";
import type { Backend, Meta } from "./api";
import type { T } from "./text";

export interface Ui {
  t: T;
  lang: string;
  meta: Meta;
  backend: Backend;
}

export const UiContext = createContext<Ui | null>(null);

export function useUi(): Ui {
  const v = useContext(UiContext);
  if (!v) throw new Error("UiContext missing");
  return v;
}

export function store(key: string, value: string | null): void {
  try {
    if (value == null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    /* private mode or blocked storage: the page still works */
  }
}

export function recall(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export const isPhoneLayout = () => window.matchMedia("(max-width: 1023px)").matches;
export const prefersReducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
export const scrollBehavior = (): ScrollBehavior => (prefersReducedMotion() ? "auto" : "smooth");

/** BCP 47 tag for Intl formatting (Chhattisgarhi formats like Hindi). */
export const intlLocale = (lang: string) => `${lang === "hne" ? "hi" : lang}-IN`;
