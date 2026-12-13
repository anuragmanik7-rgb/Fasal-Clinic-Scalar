// "Plans & access": a working demo of how access is gated by phone number. Runs only in the browser:
// no real payment is taken and nothing typed here is sent anywhere.
import { useState, type RefObject } from "react";
import { BadgeCheck, CircleAlert, Lock, MessageCircle, Phone, ShieldCheck, Smartphone, Wallet } from "lucide-react";
import { useUi } from "@/lib/ui";
import { cn } from "@/lib/utils";

type Status = "covered" | "paid" | "expired" | "none";
type Rec = { status: Status; who: string; until?: string };

const DEMO: Record<string, Rec> = {
  "9876500001": { status: "covered", who: "Abhanpur FPO, Raipur (paid by the state)", until: "31 Mar 2027" },
  "9876500002": { status: "expired", who: "Individual plan", until: "30 Nov 2026" },
  "9876500003": { status: "none", who: "" },
};

const T = {
  en: {
    lead: "How Fasal Clinic decides who gets full answers. Every WhatsApp message arrives with the sender's phone number, which WhatsApp has already verified, so the gate is one lookup before the bot answers. This is a working demo: no real payment is taken and nothing you type leaves this page.",
    free_t: "Free for everyone",
    free: ["Weather and rain alerts", "Kisan Call Centre and KVK numbers", "Tele-MANAS 14416 crisis line, always open"],
    full_t: "Full access",
    full: ["Is the trader's price fair? Better mandi", "Leaf doctor + downloadable report", "72-hour crop-loss claim, pre-filled", "WhatsApp voice notes, 24x7"],
    who_t: "Who pays",
    who: ["Most farmers: free to them, paid by the state or their FPO, per district", "Or the farmer: ₹99 a year (planning price)"],
    try_t: "Try the gate",
    try_l: "Phone number (demo)",
    check: "Check access",
    demo_nums: "Demo numbers:",
    d1: "covered by FPO", d2: "expired", d3: "not registered",
    bot: "What the WhatsApp bot does",
    r_ok: (r: Rec) => `Full access ✅ ${r.who}${r.until ? `, valid till ${r.until}` : ""}. The question is answered in full.`,
    r_exp: (r: Rec) => `Plan expired on ${r.until}. Free basics still work. Reply with a renewal link: ₹99 for a year.`,
    r_none: "Not registered. Free basics still work. Reply: \"Pay ₹99 a year, or ask your FPO or KVK to add you.\"",
    pay: "Pay ₹99 (demo)",
    paid_note: "Demo payment done. In production this is a UPI payment link (Razorpay); its webhook adds the number to the paid list.",
    how_t: "How the gate works",
    how: [
      "Farmer sends a WhatsApp voice note. Twilio signs the request; we reject anything unsigned.",
      "We look up the sender's number in the paid list (paid-until date, plan).",
      "Paid or covered: full answer. Not paid: free basics + a payment link. Crisis line: always open.",
      "The state is billed per active, covered farmer each month, from the message log.",
    ],
    lists_t: "Where the paid list comes from",
    lists: ["State or FPO member lists (PM-KISAN / AgriStack farmer IDs) for district contracts", "UPI payments for individual plans", "Web users log in with a one-time SMS code; same lookup"],
    invalid: "Enter a 10-digit mobile number.",
  },
  hi: {
    lead: "फ़सल क्लिनिक कैसे तय करता है कि पूरा जवाब किसे मिले। हर WhatsApp संदेश के साथ भेजने वाले का फ़ोन नंबर आता है, जिसे WhatsApp पहले ही सत्यापित कर चुका है, इसलिए जवाब देने से पहले बस एक जाँच होती है। यह चलता हुआ डेमो है: कोई असली भुगतान नहीं, और यहाँ लिखा कुछ भी इस पेज से बाहर नहीं जाता।",
    free_t: "सबके लिए मुफ़्त",
    free: ["मौसम और बारिश की चेतावनी", "किसान कॉल सेंटर और KVK नंबर", "Tele-MANAS 14416 संकट हेल्पलाइन, हमेशा खुली"],
    full_t: "पूरी सुविधा",
    full: ["व्यापारी का भाव सही है? बेहतर मंडी", "पत्ती डॉक्टर + डाउनलोड रिपोर्ट", "72 घंटे का फ़सल नुकसान दावा, पहले से भरा", "WhatsApp वॉइस नोट, 24x7"],
    who_t: "भुगतान कौन करता है",
    who: ["ज़्यादातर किसान: उनके लिए मुफ़्त, राज्य या FPO ज़िले के हिसाब से भुगतान करता है", "या किसान ख़ुद: ₹99 साल भर (योजना मूल्य)"],
    try_t: "जाँच आज़माएँ",
    try_l: "फ़ोन नंबर (डेमो)",
    check: "जाँचें",
    demo_nums: "डेमो नंबर:",
    d1: "FPO से कवर", d2: "समाप्त", d3: "पंजीकृत नहीं",
    bot: "WhatsApp बॉट क्या करता है",
    r_ok: (r: Rec) => `पूरी सुविधा ✅ ${r.who}${r.until ? `, ${r.until} तक` : ""}। सवाल का पूरा जवाब मिलता है।`,
    r_exp: (r: Rec) => `प्लान ${r.until} को समाप्त। मुफ़्त सुविधाएँ चलती रहेंगी। जवाब में नवीनीकरण लिंक: ₹99 साल भर।`,
    r_none: "पंजीकृत नहीं। मुफ़्त सुविधाएँ चलती रहेंगी। जवाब: \"₹99 साल भर दें, या अपने FPO या KVK से जुड़वाएँ।\"",
    pay: "₹99 दें (डेमो)",
    paid_note: "डेमो भुगतान हो गया। असल में यह UPI भुगतान लिंक (Razorpay) होगा; उसका वेबहुक नंबर को पेड सूची में जोड़ देगा।",
    how_t: "जाँच कैसे होती है",
    how: [
      "किसान WhatsApp पर वॉइस नोट भेजता है। Twilio अनुरोध पर हस्ताक्षर करता है; बिना हस्ताक्षर वाला हम अस्वीकार करते हैं।",
      "हम भेजने वाले का नंबर पेड सूची में देखते हैं (कब तक, कौन सा प्लान)।",
      "पेड या कवर: पूरा जवाब। पेड नहीं: मुफ़्त सुविधाएँ + भुगतान लिंक। संकट हेल्पलाइन: हमेशा खुली।",
      "राज्य को हर महीने सक्रिय, कवर किसानों के हिसाब से बिल, संदेश लॉग से।",
    ],
    lists_t: "पेड सूची कहाँ से आती है",
    lists: ["ज़िला अनुबंध के लिए राज्य या FPO की सदस्य सूची (PM-KISAN / AgriStack किसान ID)", "व्यक्तिगत प्लान के लिए UPI भुगतान", "वेब पर SMS के एक बार वाले कोड से लॉगिन; वही जाँच"],
    invalid: "10 अंकों का मोबाइल नंबर लिखें।",
  },
};

function Card({ title, items, Icon, tone }: { title: string; items: string[]; Icon: typeof Lock; tone: string }) {
  return (
    <div className="rounded-2xl border border-rule bg-card p-5">
      <h2 className={cn("flex items-center gap-2 text-lg font-bold", tone)}>
        <Icon className="size-5" aria-hidden="true" />
        {title}
      </h2>
      <ul className="mt-3 list-disc space-y-1.5 pl-5 text-ink-soft">
        {items.map((i) => (
          <li key={i}>{i}</li>
        ))}
      </ul>
    </div>
  );
}

export function PlansSection({ headingRef }: { headingRef: RefObject<HTMLHeadingElement | null> }) {
  const { t, lang } = useUi();
  const x = lang === "hi" || lang === "hne" ? T.hi : T.en;
  const [num, setNum] = useState("");
  const [paidNow, setPaidNow] = useState<Record<string, boolean>>({});
  const [res, setRes] = useState<{ n: string; r: Rec } | null>(null);
  const [err, setErr] = useState(false);

  const check = (raw: string) => {
    const n = raw.replace(/\D/g, "").slice(-10);
    if (n.length !== 10) {
      setErr(true);
      setRes(null);
      return;
    }
    setErr(false);
    const r: Rec = paidNow[n] ? { status: "paid", who: "Individual plan", until: "13 Dec 2027" } : (DEMO[n] ?? { status: "none", who: "" });
    setRes({ n, r });
  };
  const pay = () => {
    if (!res) return;
    setPaidNow((p) => ({ ...p, [res.n]: true }));
    setRes({ n: res.n, r: { status: "paid", who: "Individual plan", until: "13 Dec 2027" } });
  };

  const ok = res && (res.r.status === "covered" || res.r.status === "paid");

  return (
    <section className="mx-auto max-w-5xl px-4 pb-24 pt-6 md:px-8" aria-labelledby="plans-title">
      <h1 id="plans-title" ref={headingRef} tabIndex={-1} className="t-display-s outline-none">
        {t("nav_plans")}
      </h1>
      <p className="mt-2 max-w-[75ch] text-ink-soft">{x.lead}</p>

      <div className="mt-6 grid gap-4 md:grid-cols-3">
        <Card title={x.free_t} items={x.free} Icon={ShieldCheck} tone="text-field" />
        <Card title={x.full_t} items={x.full} Icon={BadgeCheck} tone="text-haldi" />
        <Card title={x.who_t} items={x.who} Icon={Wallet} tone="text-ink" />
      </div>

      <div className="mt-8 grid gap-6 md:grid-cols-2">
        {/* The gate */}
        <div className="rounded-2xl border-2 border-haldi/60 bg-card p-5">
          <h2 className="flex items-center gap-2 text-lg font-bold">
            <Lock className="size-5" aria-hidden="true" />
            {x.try_t}
          </h2>
          <form
            className="mt-3 flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              check(num);
            }}
          >
            <label className="sr-only" htmlFor="plan-num">
              {x.try_l}
            </label>
            <div className="flex flex-1 items-center gap-2 rounded-xl border border-rule bg-paper px-3">
              <Phone className="size-4 text-ink-soft" aria-hidden="true" />
              <span className="text-ink-soft">+91</span>
              <input
                id="plan-num"
                inputMode="numeric"
                autoComplete="off"
                placeholder={x.try_l}
                value={num}
                onChange={(e) => setNum(e.target.value)}
                className="min-h-12 w-full bg-transparent outline-none"
              />
            </div>
            <button type="submit" className="min-h-12 rounded-xl bg-ink px-4 font-semibold text-paper">
              {x.check}
            </button>
          </form>
          <p className="mt-3 text-sm text-ink-soft">
            {x.demo_nums}{" "}
            {[
              ["9876500001", x.d1],
              ["9876500002", x.d2],
              ["9876500003", x.d3],
            ].map(([n, l]) => (
              <button
                key={n}
                type="button"
                onClick={() => {
                  setNum(n);
                  check(n);
                }}
                className="mr-2 mt-1 rounded-full border border-rule px-3 py-1 font-mono text-xs hover:border-haldi"
              >
                {n} · {l}
              </button>
            ))}
          </p>
          {err && <p className="mt-3 text-laterite">{x.invalid}</p>}

          {res && (
            <div className={cn("mt-4 rounded-xl border p-4", ok ? "border-field/50 bg-field/10" : "border-laterite/40 bg-laterite/10")}>
              <p className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-ink-soft">
                <MessageCircle className="size-4" aria-hidden="true" />
                {x.bot}
              </p>
              <p className="mt-2 flex gap-2 font-semibold">
                {ok ? <BadgeCheck className="size-5 shrink-0 text-field" /> : <CircleAlert className="size-5 shrink-0 text-laterite" />}
                <span>{ok ? x.r_ok(res.r) : res.r.status === "expired" ? x.r_exp(res.r) : x.r_none}</span>
              </p>
              {!ok && (
                <button type="button" onClick={pay} className="mt-3 inline-flex min-h-11 items-center gap-2 rounded-full bg-haldi px-5 font-semibold text-haldi-ink">
                  <Wallet className="size-4" aria-hidden="true" />
                  {x.pay}
                </button>
              )}
              {res.r.status === "paid" && <p className="mt-2 text-sm text-ink-soft">{x.paid_note}</p>}
            </div>
          )}
        </div>

        {/* How it works */}
        <div className="space-y-4">
          <div className="rounded-2xl border border-rule bg-card p-5">
            <h2 className="flex items-center gap-2 text-lg font-bold">
              <Smartphone className="size-5" aria-hidden="true" />
              {x.how_t}
            </h2>
            <ol className="mt-3 space-y-2">
              {x.how.map((h, i) => (
                <li key={h} className="flex gap-3 text-ink-soft">
                  <span className="grid size-6 shrink-0 place-items-center rounded-full bg-ink text-xs font-bold text-paper">{i + 1}</span>
                  <span>{h}</span>
                </li>
              ))}
            </ol>
          </div>
          <Card title={x.lists_t} items={x.lists} Icon={ShieldCheck} tone="text-ink" />
        </div>
      </div>
    </section>
  );
}
