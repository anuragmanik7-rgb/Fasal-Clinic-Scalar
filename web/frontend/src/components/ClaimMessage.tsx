// The pre-filled PMFBY loss intimation: what the farmer reads out on 14447 or sends to the insurer.
import { Check, ClipboardCopy, MessageCircle, UserRound } from "lucide-react";
import { useState } from "react";
import type { ClaimIntimation } from "@/lib/api";
import { useUi } from "@/lib/ui";

/* ── The registered farmer: saved once on this phone, filled into every claim message ── */
type Farmer = { name: string; mobile: string; village: string; policy: string; area: string };
const FARMER_KEY = "fasal_farmer";
const FIELDS: (keyof Farmer)[] = ["name", "mobile", "village", "policy", "area"];
// line of the intimation (after the title) that each field fills: name, mobile, village/khasra, policy, area
const LINE: Record<keyof Farmer, number> = { name: 1, mobile: 2, village: 3, policy: 4, area: 6 };
const BLANK = "________";

function loadFarmer(): Farmer | null {
  try {
    const f = JSON.parse(localStorage.getItem(FARMER_KEY) || "null") as Farmer | null;
    return f && f.name ? f : null;
  } catch {
    return null;
  }
}

/** The intimation with the registered farmer's details in place of the blank lines. */
export function fillFarmer(text: string, f: Farmer | null): string {
  if (!f) return text;
  const lines = text.split("\n");
  for (const k of FIELDS) {
    const i = LINE[k];
    const v = (f[k] || "").trim();
    if (v && lines[i]?.includes(BLANK)) lines[i] = lines[i].replace(BLANK, v);
  }
  return lines.join("\n");
}

const WORDS: Record<string, [string, string, string, string]> = {
  // register, registered, save, edit
  en: ["Register farmer (once)", "Registered farmer", "Save", "Edit"],
  hi: ["किसान पंजीकरण (एक बार)", "पंजीकृत किसान", "सहेजें", "बदलें"],
  hne: ["किसान पंजीयन (एक बार)", "पंजीकृत किसान", "सहेजव", "बदलव"],
  mr: ["शेतकरी नोंदणी (एकदाच)", "नोंदणीकृत शेतकरी", "जतन करा", "बदला"],
};

function RegisterFarmer({ labels, lang, farmer, onSave }: {
  labels: Record<keyof Farmer, string>; lang: string; farmer: Farmer | null; onSave: (f: Farmer | null) => void;
}) {
  const w = WORDS[lang] ?? WORDS.en;
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<Farmer>(farmer ?? { name: "", mobile: "", village: "", policy: "", area: "" });
  if (!open)
    return (
      <div className="mt-2 flex flex-wrap items-center gap-2 text-[15px]">
        <UserRound className="size-5 text-ink-soft" aria-hidden="true" />
        {farmer ? (
          <span>
            {w[1]}: <strong>{farmer.name}</strong>
          </span>
        ) : null}
        <button type="button" className="btn btn-line" onClick={() => setOpen(true)}>
          {farmer ? w[3] : w[0]}
        </button>
      </div>
    );
  return (
    <form
      className="mt-2 grid gap-2 rounded-md border border-rule bg-paper p-3"
      onSubmit={(e) => {
        e.preventDefault();
        const f = { ...draft, name: draft.name.trim() };
        try {
          localStorage.setItem(FARMER_KEY, JSON.stringify(f));
        } catch {
          /* private mode: keep it for this visit */
        }
        onSave(f.name ? f : null);
        setOpen(false);
      }}
    >
      {FIELDS.map((k) => (
        <label key={k} className="grid gap-1 text-[15px]">
          <span className="text-ink-soft">{labels[k]}</span>
          <input
            className="rounded-md border border-rule bg-paper px-3 py-2"
            value={draft[k]}
            inputMode={k === "mobile" ? "tel" : k === "area" ? "decimal" : "text"}
            onChange={(e) => setDraft({ ...draft, [k]: e.target.value })}
          />
        </label>
      ))}
      <button type="submit" className="btn btn-primary justify-self-start">
        {w[2]}
      </button>
    </form>
  );
}

export function ClaimMessage({ m: raw }: { m: ClaimIntimation }) {
  const { t } = useUi();
  const [copied, setCopied] = useState(false);
  const [farmer, setFarmer] = useState<Farmer | null>(loadFarmer);
  const m = { ...raw, text: fillFarmer(raw.text, farmer), text_en: fillFarmer(raw.text_en, farmer) };
  const label = (i: number) => (raw.text.split("\n")[i] || "").split(":")[0].trim();
  const labels = { name: label(1), mobile: label(2), village: label(3), policy: label(4), area: label(6) };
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
      <RegisterFarmer labels={labels} lang={m.lang} farmer={farmer} onSave={setFarmer} />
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
