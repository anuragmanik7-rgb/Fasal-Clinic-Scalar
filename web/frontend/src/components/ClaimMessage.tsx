// The pre-filled PMFBY loss intimation: what the farmer reads out on 14447 or sends to the insurer.
import { Check, ClipboardCopy, MessageCircle } from "lucide-react";
import { useState } from "react";
import type { ClaimIntimation } from "@/lib/api";
import { useUi } from "@/lib/ui";

export function ClaimMessage({ m }: { m: ClaimIntimation }) {
  const { t } = useUi();
  const [copied, setCopied] = useState(false);
  const both = m.lang !== "en" ? `${m.text}\n\n${m.text_en}` : m.text_en;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(both);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      /* clipboard blocked: the text is on screen to read out */
    }
  };
  const share = async () => {
    const nav = navigator as Navigator & { share?: (d: { text: string }) => Promise<void> };
    if (nav.share) {
      try {
        await nav.share({ text: both });
        return;
      } catch {
        /* cancelled or unsupported: fall back to WhatsApp */
      }
    }
    window.open(`https://wa.me/?text=${encodeURIComponent(both)}`, "_blank", "noopener");
  };
  return (
    <div className="mt-4 border-t border-rule pt-3">
      <p className="t-label">{t("int_title")}</p>
      <p className="mt-1 text-[15px] leading-snug text-ink-soft">{t("int_hint")}</p>
      <pre className="mt-2 whitespace-pre-wrap rounded-md border border-rule bg-paper px-3 py-2.5 font-sans text-[15px] leading-relaxed">
        {m.text}
      </pre>
      {m.lang !== "en" && (
        <details className="mt-2">
          <summary className="cursor-pointer text-[15px] text-ink-soft">{t("int_english")}</summary>
          <pre lang="en" className="mt-1 whitespace-pre-wrap rounded-md border border-rule bg-paper px-3 py-2.5 font-sans text-[15px] leading-relaxed">
            {m.text_en}
          </pre>
        </details>
      )}
      <div className="mt-2 flex flex-wrap gap-2">
        <button type="button" className="btn btn-line" onClick={copy}>
          {copied ? <Check className="size-5" aria-hidden="true" /> : <ClipboardCopy className="size-5" aria-hidden="true" />}
          <span aria-live="polite">{copied ? t("int_copied") : t("int_copy")}</span>
        </button>
        <button type="button" className="btn btn-line" onClick={share}>
          <MessageCircle className="size-5" aria-hidden="true" />
          <span>{t("int_share")}</span>
        </button>
      </div>
    </div>
  );
}
