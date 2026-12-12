// The safety net: when a farmer sounds hopeless, a calm full screen with one huge "Call now" (Tele-MANAS, free,
// day and night) and the Kisan Call Centre. Once the spoken reply ends (or after 5 s without audio) the phone's
// dialer opens with the number filled in; the farmer only has to press call.
import { ArrowLeft, HeartHandshake, Phone } from "lucide-react";
import { useEffect, useRef } from "react";
import type { DistressCard } from "@/lib/api";
import { useUi } from "@/lib/ui";

interface Props {
  data: DistressCard;
  text: string;
  /** true once the dialer is about to open */
  dialing: boolean;
  onBack: () => void;
}

export function DistressOverlay({ data, text, dialing, onBack }: Props) {
  const { t, lang } = useUi();
  const callRef = useRef<HTMLAnchorElement>(null);
  const nums = data.numbers ?? [];
  const primary = nums.find((n) => n.tel === data.primary_tel) ?? nums[0];
  const kisan = nums.find((n) => n !== primary && (n.key === "kisan" || n.key === "kisan_call_center" || n.number.includes("1551"))) ?? nums.find((n) => n !== primary);
  useEffect(() => {
    callRef.current?.focus({ preventScroll: true });
  }, []);

  return (
    <div role="alertdialog" aria-modal="true" aria-labelledby="dz-title" aria-describedby="dz-text" className="fixed inset-0 z-[60] overflow-y-auto" style={{ background: "linear-gradient(180deg,#fff7ea 0%,#fde9c8 100%)", color: "#3b2a14" }}>
      <div className="mx-auto flex min-h-dvh w-full max-w-lg flex-col px-5 pb-8 pt-6">
        <button type="button" className="btn btn-quiet self-start" onClick={onBack} style={{ color: "#3b2a14" }}>
          <ArrowLeft className="size-5" aria-hidden="true" />
          <span>{t("dz_back")}</span>
        </button>
        <div className="flex flex-1 flex-col items-center justify-center gap-5 py-6 text-center">
          <span className="grid size-20 place-items-center rounded-full" style={{ background: "#f6c66b" }}>
            <HeartHandshake className="size-10" aria-hidden="true" />
          </span>
          <h2 id="dz-title" className="text-[30px] font-bold leading-tight">
            {t("dz_title")}
          </h2>
          {text && (
            <p id="dz-text" lang={lang} className="max-w-[34ch] text-[20px] font-medium leading-snug">
              {text}
            </p>
          )}
          <p className="max-w-[34ch] text-[17px] leading-snug opacity-80">{t("dz_body")}</p>
          {primary && (
            <a
              ref={callRef}
              href={data.primary_tel || primary.tel}
              className="mt-2 flex min-h-20 w-full items-center justify-center gap-3 rounded-2xl px-5 text-[24px] font-bold shadow-lg active:scale-[0.98]"
              style={{ background: "#2f7d4f", color: "#fff" }}
            >
              <Phone className="size-8" aria-hidden="true" />
              <span>{t("dz_call", { number: primary.number })}</span>
            </a>
          )}
          {primary?.name && <p className="-mt-2 text-[15px] opacity-80">{primary.name}</p>}
          {kisan && (
            <a href={kisan.tel} className="flex min-h-14 w-full items-center justify-center gap-3 rounded-xl border-2 px-5 text-[19px] font-semibold" style={{ borderColor: "#2f7d4f", color: "#2f7d4f" }}>
              <Phone className="size-6" aria-hidden="true" />
              <span>{t("dz_kisan", { number: kisan.number })}</span>
            </a>
          )}
          {dialing && (
            <p className="text-[15px] opacity-80" aria-live="polite">
              {t("dz_opening")}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
