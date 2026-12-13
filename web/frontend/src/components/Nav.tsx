// Section tabs: a strip under the masthead from 768px up, a bottom bar on phones. Plain hash links.
import { ClipboardCheck, FileText, CloudSunRain, Leaf, LifeBuoy, MessageCircle, Mic, Scale, Smartphone, Sparkles, Wallet, type LucideIcon } from "lucide-react";
import { hrefFor, type Section } from "@/lib/route";
import { useUi } from "@/lib/ui";
import { cn } from "@/lib/utils";

const ITEMS: { s: Section; key: string; Icon: LucideIcon }[] = [
  { s: "ask", key: "nav_ask", Icon: Mic },
  { s: "check", key: "nav_check", Icon: Leaf },
  { s: "weather", key: "nav_weather", Icon: CloudSunRain },
  { s: "market", key: "market_title", Icon: Scale },
  { s: "loss", key: "nav_loss", Icon: ClipboardCheck },
  { s: "help", key: "nav_help", Icon: LifeBuoy },
  { s: "why", key: "nav_why", Icon: Sparkles },
  { s: "samples", key: "nav_samples", Icon: FileText },
  { s: "phone", key: "nav_phone", Icon: Smartphone },
  { s: "whatsapp", key: "nav_whatsapp", Icon: MessageCircle },
  { s: "plans", key: "nav_plans", Icon: Wallet },
];

/** Inside the phone-frame demo (an iframe) the "Phone app" tab would nest the demo in itself, so hide it there. */
const inFrame = typeof window !== "undefined" && window.self !== window.top;
const STRIP_ITEMS = ITEMS.filter((i) => !(inFrame && (i.s === "phone" || i.s === "whatsapp" || i.s === "plans")));
/** The phone bottom bar never shows "Phone app": on a phone the app is already the phone app. */
const BAR_ITEMS = ITEMS.filter((i) => i.s !== "phone" && i.s !== "plans" && i.s !== "whatsapp");

export interface NavState {
  section: Section;
  /** a diagnosis is running: a pulsing haldi dot on "Check crop" */
  running: boolean;
  /** a new crop-loss record arrived and has not been opened yet */
  lossNew: boolean;
  /** a high weather alert for the selected crop: a laterite dot on "Weather & water" */
  wxHigh: boolean;
}

function Dot({ s, running, lossNew, wxHigh, ring }: { s: Section; running: boolean; lossNew: boolean; wxHigh: boolean; ring: string }) {
  const { t } = useUi();
  const on = (s === "check" && running) || (s === "loss" && lossNew) || (s === "weather" && wxHigh);
  if (!on) return null;
  return (
    <>
      <span
        aria-hidden="true"
        className={cn("absolute -right-1 -top-0.5 size-2.5 rounded-full ring-2", ring, s === "weather" ? "bg-laterite" : "bg-haldi", s === "check" && "rec-dot")}
      />
      {s === "check" && <span className="sr-only"> · {t("state_working")}</span>}
      {s === "weather" && <span className="sr-only"> · {t("alert_level_high")}</span>}
    </>
  );
}

/** ≥768px: tabs under the wordmark, the active one underlined in haldi. */
export function TabStrip({ section, running, lossNew, wxHigh }: NavState) {
  const { t } = useUi();
  return (
    <nav className="hidden md:block">
      <ul className="-mb-px flex flex-wrap gap-x-1">
        {STRIP_ITEMS.map(({ s, key, Icon }) => {
          const on = s === section;
          return (
            <li key={s}>
              <a
                href={hrefFor(s)}
                aria-current={on ? "page" : undefined}
                className={cn(
                  "relative inline-flex min-h-12 items-center gap-2 rounded-t-sm px-3 font-semibold transition-colors",
                  on ? "text-ink" : "text-ink-soft hover:text-ink",
                )}
              >
                <span className="relative">
                  <Icon className="size-5" aria-hidden="true" />
                  <Dot s={s} running={running} lossNew={lossNew} wxHigh={wxHigh} ring="ring-paper" />
                </span>
                <span>{t(key)}</span>
                <span aria-hidden="true" className={cn("absolute inset-x-2 bottom-0 h-[3px] rounded-full", on ? "bg-haldi" : "bg-transparent")} />
              </a>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

/** Phones: a fixed bottom bar, icon over label. Labels wrap to two lines rather than lose words. */
export function TabBar({ section, running, lossNew, wxHigh }: NavState) {
  const { t } = useUi();
  return (
    <nav className="border-t border-rule bg-card/95 pb-safe backdrop-blur-sm md:hidden">
      {/* auto tracks: a long label (Kannada "sell or wait") takes the room a short one ("help") does not need */}
      <ul className="grid grid-cols-[repeat(8,auto)] justify-stretch">
        {BAR_ITEMS.map(({ s, key, Icon }) => {
          const on = s === section;
          return (
            <li key={s} className="min-w-0">
              <a
                href={hrefFor(s)}
                aria-current={on ? "page" : undefined}
                className={cn(
                  "relative flex min-h-14 min-w-11 flex-col items-center justify-start gap-1 px-0.5 pb-1.5 pt-2 text-center",
                  on ? "text-ink" : "text-ink-soft",
                )}
              >
                <span aria-hidden="true" className={cn("absolute inset-x-3 top-0 h-[3px] rounded-b-full", on ? "bg-haldi" : "bg-transparent")} />
                <span className="relative">
                  <Icon className="size-[22px]" aria-hidden="true" />
                  <Dot s={s} running={running} lossNew={lossNew} wxHigh={wxHigh} ring="ring-card" />
                </span>
                <span className={cn("block text-[12px] leading-[1.15] [overflow-wrap:break-word]", on ? "font-semibold" : "font-medium")}>{t(key)}</span>
              </a>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
