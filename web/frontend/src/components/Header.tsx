import * as Dialog from "@radix-ui/react-dialog";
import { Check, ChevronDown, Languages, Moon, Phone, Sun, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { cn } from "@/lib/utils";
import { useUi } from "@/lib/ui";

export const KISAN_TEL = "tel:18001801551";
export const KISAN_NUMBER = "1800-180-1551";

interface HeaderProps {
  theme: "light" | "dark";
  onTheme: (t: "light" | "dark") => void;
  onLang: (code: string) => void;
  /** the section tabs, shown under the masthead from 768px up */
  nav?: ReactNode;
}

export function Header({ theme, onTheme, onLang, nav }: HeaderProps) {
  const { t, lang, meta } = useUi();
  const current = meta.languages.find((l) => l.code === lang);
  // ?mock=1&sheet=1 opens the language sheet on load (development screenshots).
  const [open, setOpen] = useState(() => /[?&]mock=1/.test(location.search) && /[?&]sheet=1/.test(location.search));
  const [bottom, setBottom] = useState(() => window.matchMedia("(max-width: 767px)").matches);
  useEffect(() => {
    const mq = window.matchMedia("(max-width: 767px)");
    const on = () => setBottom(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);

  const next = theme === "dark" ? "light" : "dark";

  return (
    <header className="mx-auto w-full max-w-page px-4 pt-3 md:px-6 md:pt-5">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <a href="#/ask" className="mr-auto flex min-h-12 min-w-0 items-baseline gap-3 rounded-sm">
          <span className="wordmark">{t("brand")}</span>
          <span className="t-label hidden text-ink-soft sm:inline">{t("tagline")}</span>
        </a>

        <Dialog.Root open={open} onOpenChange={setOpen}>
          <Dialog.Trigger asChild>
            <button type="button" className="btn btn-quiet gap-2" aria-label={`${t("language")}: ${current?.native ?? lang}`}>
              <Languages className="size-5" aria-hidden="true" />
              <span>{current?.native ?? lang}</span>
              <ChevronDown className="size-4 text-ink-soft" aria-hidden="true" />
            </button>
          </Dialog.Trigger>
          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 z-40 bg-ink/40 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
            <Dialog.Content
              className={cn(
                "fixed z-50 flex flex-col bg-card text-ink shadow-[0_0_0_1px_hsl(var(--rule))] focus:outline-none",
                "data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:duration-200 data-[state=open]:duration-300",
                bottom
                  ? "inset-x-0 bottom-0 max-h-[88dvh] rounded-t-xl data-[state=closed]:slide-out-to-bottom data-[state=open]:slide-in-from-bottom"
                  : "inset-y-0 right-0 w-[380px] max-w-[92vw] data-[state=closed]:slide-out-to-right data-[state=open]:slide-in-from-right",
              )}
            >
              <div className="flex items-center justify-between border-b border-rule px-5 py-3">
                <Dialog.Title className="t-h3">{t("language")}</Dialog.Title>
                <Dialog.Close className="btn btn-quiet -mr-2 gap-2 text-[15px]">
                  <X className="size-5" aria-hidden="true" />
                  <span>{t("close")}</span>
                </Dialog.Close>
              </div>
              <Dialog.Description className="sr-only">{t("tagline")}</Dialog.Description>
              <ul className="overflow-y-auto overscroll-contain px-2 py-2 pb-safe" role="list">
                {meta.languages.map((l) => {
                  const on = l.code === lang;
                  return (
                    <li key={l.code}>
                      <button
                        type="button"
                        lang={l.code}
                        aria-current={on ? "true" : undefined}
                        onClick={() => {
                          onLang(l.code);
                          setOpen(false);
                        }}
                        className={cn(
                          "flex min-h-14 w-full items-center gap-4 rounded-md px-4 py-2 text-left",
                          on ? "bg-ink/[0.07]" : "hover:bg-ink/[0.04]",
                        )}
                      >
                        <span className="t-h3 flex-1 font-semibold">{l.native}</span>
                        {l.native !== l.name && (
                          <span className="t-label text-ink-soft" lang="en">
                            {l.name}
                          </span>
                        )}
                        <Check className={cn("size-5 text-dhaan", on ? "opacity-100" : "opacity-0")} aria-hidden="true" />
                      </button>
                    </li>
                  );
                })}
              </ul>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>

        <a href={KISAN_TEL} className="btn btn-quiet hidden gap-2 md:inline-flex">
          <Phone className="size-5" aria-hidden="true" />
          <span>{t("helpline_short")}</span>
          <span className="t-num">{KISAN_NUMBER}</span>
        </a>

        <button
          type="button"
          className="btn btn-quiet gap-2"
          onClick={() => onTheme(next)}
          aria-label={t(next === "dark" ? "theme_dark" : "theme_light")}
        >
          {next === "dark" ? <Moon className="size-5" aria-hidden="true" /> : <Sun className="size-5" aria-hidden="true" />}
          <span>{t(next === "dark" ? "theme_dark" : "theme_light")}</span>
        </button>
      </div>

      {/* Phone: the helpline gets its own line so it stays one tap away. */}
      <a href={KISAN_TEL} className="mb-1 flex min-h-12 items-center gap-2 rounded-sm text-[15px] font-medium md:hidden">
        <Phone className="size-[18px]" aria-hidden="true" />
        <span>{t("helpline_short")}</span>
        <span className="t-num">{KISAN_NUMBER}</span>
      </a>
      {nav}
      <div className="border-b border-rule" />
    </header>
  );
}
