// "Phone app": the live app running inside a phone frame (an iframe of this same site), plus how to install it.
import { useEffect, useState, type RefObject } from "react";
import { Check, Download, Smartphone } from "lucide-react";
import { useUi } from "@/lib/ui";
import { cn } from "@/lib/utils";
import { WhatsAppLine } from "./WhatsAppLine";

type Txt = Record<string, string>;
const EN: Txt = {
  lead: "Fasal Clinic installs on a phone like an app: its own icon on the home screen, opens full-screen with no browser bar, and works on any Android phone or iPhone. No app store and no download size to worry about. Below is the live app, running inside a phone frame. Tap the screens to try it.",
  screens: "Show a screen",
  install_t: "Install it on your phone",
  install_btn: "Install app",
  installed: "Installed: open it from your home screen",
  android: "Android (Chrome): open the site, tap ⋮ (top right), then “Install app” or “Add to Home screen”.",
  iphone: "iPhone (Safari): open the site, tap Share, then “Add to Home Screen”.",
  qr: "Scan to open Fasal Clinic on your phone",
  note: "Prices, weather and answers always come live from the server. If the network drops, the app still opens and tells the farmer to try again.",
  live: "Live app, not a recording",
};
const HI: Txt = {
  lead: "फ़सल क्लिनिक फ़ोन पर ऐप की तरह इंस्टॉल होता है: होम स्क्रीन पर अपना आइकन, पूरी स्क्रीन पर खुलता है, किसी भी Android फ़ोन या iPhone पर चलता है। न ऐप स्टोर, न बड़ा डाउनलोड। नीचे फ़ोन के फ्रेम में असली, चलता हुआ ऐप है। स्क्रीन बदलकर आज़माएँ।",
  screens: "स्क्रीन चुनें",
  install_t: "अपने फ़ोन पर इंस्टॉल करें",
  install_btn: "ऐप इंस्टॉल करें",
  installed: "इंस्टॉल हो गया: होम स्क्रीन से खोलें",
  android: "Android (Chrome): साइट खोलें, ऊपर दाईं ओर ⋮ दबाएँ, फिर “ऐप इंस्टॉल करें” या “होम स्क्रीन पर जोड़ें”।",
  iphone: "iPhone (Safari): साइट खोलें, Share दबाएँ, फिर “Add to Home Screen”।",
  qr: "फ़ोन पर फ़सल क्लिनिक खोलने के लिए स्कैन करें",
  note: "भाव, मौसम और जवाब हमेशा सर्वर से ताज़ा आते हैं। नेटवर्क चला जाए तो भी ऐप खुलता है और दोबारा कोशिश करने को कहता है।",
  live: "असली ऐप, रिकॉर्डिंग नहीं",
};

const SCREENS: { hash: string; key: string }[] = [
  { hash: "#/ask", key: "nav_ask" },
  { hash: "#/check", key: "nav_check" },
  { hash: "#/market", key: "market_title" },
  { hash: "#/weather", key: "nav_weather" },
  { hash: "#/loss", key: "nav_loss" },
  { hash: "#/samples", key: "nav_samples" },
];

type InstallEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> };
declare global {
  interface Window {
    __fcInstall?: InstallEvent;
  }
}

export function PhoneSection({ headingRef }: { headingRef: RefObject<HTMLHeadingElement | null> }) {
  const { t, lang } = useUi();
  const x = lang === "hi" || lang === "hne" ? HI : EN;
  const [screen, setScreen] = useState("#/ask");
  const [canInstall, setCanInstall] = useState(() => !!window.__fcInstall);
  const [installed, setInstalled] = useState(() => window.matchMedia?.("(display-mode: standalone)").matches ?? false);

  useEffect(() => {
    const on = () => setCanInstall(!!window.__fcInstall);
    const done = () => {
      setInstalled(true);
      setCanInstall(false);
    };
    window.addEventListener("fc-installable", on);
    window.addEventListener("appinstalled", done);
    return () => {
      window.removeEventListener("fc-installable", on);
      window.removeEventListener("appinstalled", done);
    };
  }, []);

  const install = async () => {
    const ev = window.__fcInstall;
    if (!ev) return;
    await ev.prompt();
    const r = await ev.userChoice;
    if (r.outcome === "accepted") setInstalled(true);
    window.__fcInstall = undefined;
    setCanInstall(false);
  };

  // listen=0: the framed app does not open the mic or the welcome popup on its own.
  const src = `/?listen=0&frame=1&lang=${encodeURIComponent(lang)}${screen}`;

  return (
    <section className="mx-auto max-w-5xl px-4 pb-24 pt-6 md:px-8" aria-labelledby="phone-title">
      <h1 id="phone-title" ref={headingRef} tabIndex={-1} className="t-display-s outline-none">
        {t("nav_phone")}
      </h1>
      <p className="mt-2 max-w-[70ch] text-ink-soft">{x.lead}</p>

      <div className="mt-6 grid items-start gap-8 md:grid-cols-[auto_1fr]">
        {/* The phone */}
        <div className="mx-auto flex flex-col items-center">
          <div className="relative rounded-[3rem] bg-[#11151f] p-3 shadow-2xl ring-1 ring-black/40">
            <div className="absolute left-1/2 top-3 z-10 h-6 w-28 -translate-x-1/2 rounded-b-2xl bg-[#11151f]" aria-hidden="true" />
            <div className="overflow-hidden rounded-[2.4rem] bg-paper">
              <iframe
                key={src}
                title="Fasal Clinic running on a phone"
                src={src}
                allow="microphone; autoplay; clipboard-write"
                className="block h-[720px] w-[360px] border-0"
              />
            </div>
          </div>
          <p className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-field">
            <span className="size-2 rounded-full bg-field" aria-hidden="true" />
            {x.live}
          </p>
        </div>

        {/* Controls and install */}
        <div className="space-y-6">
          <div>
            <h2 className="t-label font-semibold uppercase tracking-wide text-haldi">{x.screens}</h2>
            <div className="mt-2 flex flex-wrap gap-2">
              {SCREENS.map((s) => (
                <button
                  key={s.hash}
                  type="button"
                  onClick={() => setScreen(s.hash)}
                  aria-pressed={screen === s.hash}
                  className={cn(
                    "rounded-full border-2 px-4 py-2 font-semibold transition",
                    screen === s.hash ? "border-haldi bg-haldi/15 text-ink" : "border-rule bg-card text-ink-soft hover:text-ink",
                  )}
                >
                  {t(s.key)}
                </button>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-rule bg-card p-5">
            <h2 className="flex items-center gap-2 text-lg font-bold">
              <Smartphone className="size-5" aria-hidden="true" />
              {x.install_t}
            </h2>
            {installed ? (
              <p className="mt-3 inline-flex items-center gap-2 font-semibold text-field">
                <Check className="size-5" aria-hidden="true" />
                {x.installed}
              </p>
            ) : (
              canInstall && (
                <button
                  type="button"
                  onClick={install}
                  className="mt-3 inline-flex min-h-12 items-center gap-2 rounded-full bg-ink px-5 font-semibold text-paper"
                >
                  <Download className="size-5" aria-hidden="true" />
                  {x.install_btn}
                </button>
              )
            )}
            <ul className="mt-3 space-y-2 text-ink-soft">
              <li>{x.android}</li>
              <li>{x.iphone}</li>
            </ul>
            <div className="mt-4 flex items-center gap-4">
              <img src="/static/icons/qr.svg" alt="" width={132} height={132} className="rounded-lg bg-white p-1.5" />
              <p className="text-sm text-ink-soft">
                {x.qr}
                <br />
                <span className="break-all font-mono text-xs">fasal-clinic-280193226731.asia-south1.run.app</span>
              </p>
            </div>
            <p className="mt-4 text-sm text-ink-soft">{x.note}</p>
          </div>

          <WhatsAppLine />
        </div>
      </div>
    </section>
  );
}
