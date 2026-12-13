// WhatsApp tab: how to join and use the WhatsApp bot, and (with the admin PIN) the "paid members only" switch and
// the list of registered numbers. The switch and list are real: they decide who the live bot answers.
import { useEffect, useState, type RefObject } from "react";
import { KeyRound, Lock, MessageCircle, Mic, Image as ImageIcon, Plus, ShieldCheck, Trash2, Unlock } from "lucide-react";
import { useUi } from "@/lib/ui";
import { cn } from "@/lib/utils";
import { WA_JOIN, WA_LINK, WA_NUMBER } from "@/components/WhatsAppLine";

type Item = { id: string; masked: string };
type Admin = { enabled: boolean; count: number; numbers: Item[] };

const T = {
  en: {
    lead: "Fasal Clinic works inside WhatsApp too: same answers, same 7 spoken languages, no app to install.",
    join_t: "Join in 3 steps",
    join: [`Save ${WA_NUMBER} in your contacts (or tap the button below).`, `Send “${WA_JOIN}” to it. WhatsApp replies that you are connected.`, "Send “hi”. Fasal Clinic greets you and lists what it can do."],
    open: "Open WhatsApp",
    use_t: "How to use it",
    use: [
      ["Ask by voice note", "Hold the mic and speak in your language: price, weather, spray, insurance. The reply comes as a voice note and text."],
      ["Send a leaf photo", "Take a clear photo of one leaf. You get the disease, a safe treatment and when to spray."],
      ["Type if you prefer", "Hindi, Hinglish or English all work. Say “Marathi mein batao” to switch language."],
    ],
    status_on: "Paid members only: ON. Only registered numbers get answers.",
    status_off: "Open to everyone right now.",
    admin_t: "Members-only access (operator)",
    admin_lead: "Enter the admin PIN to manage who can use the bot.",
    pin: "Admin PIN",
    unlock: "Unlock",
    wrong: "Wrong PIN.",
    locked: "Too many wrong PINs. Try again in 10 minutes.",
    noadmin: "The admin PIN is not set up on this server.",
    toggle: "Enable only paid members",
    toggle_help: "When on, a number that is not registered gets one polite reply with how to join, and no answers. The crisis line is in that reply.",
    reg_t: "Register a number",
    reg_ph: "10-digit mobile number",
    reg: "Register",
    bad: "That does not look like a phone number.",
    added: "Registered.",
    list_t: "Registered numbers",
    none: "No numbers registered yet.",
    remove: "Remove",
    note: "Numbers are kept on the server only to decide access, and are shown masked. A redeploy clears the list and turns the switch off.",
  },
  hi: {
    lead: "फ़सल क्लिनिक WhatsApp में भी चलता है: वही जवाब, वही 7 बोली जाने वाली भाषाएँ, कोई ऐप नहीं।",
    join_t: "3 कदम में जुड़ें",
    join: [`${WA_NUMBER} को अपने संपर्क में सेव करें (या नीचे का बटन दबाएँ)।`, `उस पर “${WA_JOIN}” भेजें। WhatsApp बताएगा कि आप जुड़ गए।`, "“hi” भेजें। फ़सल क्लिनिक नमस्ते कहेगा और बताएगा क्या-क्या कर सकता है।"],
    open: "WhatsApp खोलें",
    use_t: "कैसे इस्तेमाल करें",
    use: [
      ["वॉइस नोट में पूछें", "माइक दबाकर अपनी भाषा में बोलें: भाव, मौसम, दवा, बीमा। जवाब वॉइस नोट और लिखकर आएगा।"],
      ["पत्ती की फोटो भेजें", "एक पत्ती की साफ़ फोटो लें। बीमारी, सुरक्षित इलाज और कब छिड़कें, सब मिलेगा।"],
      ["चाहें तो लिखें", "हिंदी, Hinglish या English, सब चलता है। भाषा बदलने के लिए “Marathi mein batao” कहें।"],
    ],
    status_on: "सिर्फ़ पेड सदस्य: चालू। केवल पंजीकृत नंबरों को जवाब मिलेगा।",
    status_off: "अभी सबके लिए खुला है।",
    admin_t: "सिर्फ़ सदस्यों के लिए (संचालक)",
    admin_lead: "बॉट कौन इस्तेमाल करे, यह तय करने के लिए एडमिन PIN डालें।",
    pin: "एडमिन PIN",
    unlock: "खोलें",
    wrong: "गलत PIN।",
    locked: "बहुत बार गलत PIN। 10 मिनट बाद कोशिश करें।",
    noadmin: "इस सर्वर पर एडमिन PIN सेट नहीं है।",
    toggle: "सिर्फ़ पेड सदस्यों के लिए चालू करें",
    toggle_help: "चालू होने पर बिना पंजीकरण वाले नंबर को एक विनम्र जवाब मिलेगा कि कैसे जुड़ें, और कोई जवाब नहीं। उस जवाब में संकट हेल्पलाइन भी है।",
    reg_t: "नंबर पंजीकृत करें",
    reg_ph: "10 अंकों का मोबाइल नंबर",
    reg: "पंजीकृत करें",
    bad: "यह फ़ोन नंबर नहीं लगता।",
    added: "पंजीकृत हो गया।",
    list_t: "पंजीकृत नंबर",
    none: "अभी कोई नंबर पंजीकृत नहीं।",
    remove: "हटाएँ",
    note: "नंबर सर्वर पर सिर्फ़ पहुँच तय करने के लिए रखे जाते हैं और छिपाकर दिखाए जाते हैं। नए डिप्लॉय पर सूची खाली हो जाती है और स्विच बंद।",
  },
};

export function WhatsAppSection({ headingRef }: { headingRef: RefObject<HTMLHeadingElement | null> }) {
  const { t, lang } = useUi();
  const x = lang === "hi" || lang === "hne" ? T.hi : T.en;
  const [pub, setPub] = useState<{ enabled: boolean; count: number } | null>(null);
  const [pin, setPin] = useState("");
  const [admin, setAdmin] = useState<Admin | null>(null);
  const [num, setNum] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetch("/api/wa-access")
      .then((r) => r.json())
      .then(setPub)
      .catch(() => setPub(null));
  }, [admin]);

  const call = async (body: Record<string, unknown>) => {
    setBusy(true);
    setMsg(null);
    try {
      const r = await fetch("/api/wa-access/admin", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin, ...body }),
      });
      const j = await r.json().catch(() => ({}));
      if (r.status === 403) {
        setAdmin(null);
        setMsg({ ok: false, text: x.wrong });
      } else if (r.status === 429) {
        setMsg({ ok: false, text: x.locked });
      } else if (r.status === 503) {
        setMsg({ ok: false, text: x.noadmin });
      } else if (j.error === "bad_number") {
        setAdmin(j as Admin);
        setMsg({ ok: false, text: x.bad });
      } else if (r.ok) {
        setAdmin(j as Admin);
        return true;
      }
    } catch {
      setMsg({ ok: false, text: "Network error" });
    } finally {
      setBusy(false);
    }
    return false;
  };

  const enabled = admin ? admin.enabled : !!pub?.enabled;

  return (
    <section className="mx-auto max-w-5xl px-4 pb-24 pt-6 md:px-8" aria-labelledby="wa-title">
      <h1 id="wa-title" ref={headingRef} tabIndex={-1} className="t-display-s outline-none">
        {t("nav_whatsapp")}
      </h1>
      <p className="mt-2 max-w-[75ch] text-ink-soft">{x.lead}</p>
      {pub && (
        <p className={cn("mt-3 inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm font-semibold", enabled ? "bg-haldi/20 text-ink" : "bg-green-ink/10 text-green-ink")}>
          {enabled ? <Lock className="size-4" aria-hidden="true" /> : <Unlock className="size-4" aria-hidden="true" />}
          {enabled ? x.status_on : x.status_off}
        </p>
      )}

      <div className="mt-6 grid gap-6 md:grid-cols-2">
        <div className="rounded-2xl border border-green-ink/40 bg-card p-5">
          <h2 className="flex items-center gap-2 text-lg font-bold text-green-ink">
            <MessageCircle className="size-5" aria-hidden="true" />
            {x.join_t}
          </h2>
          <ol className="mt-3 space-y-3">
            {x.join.map((s, i) => (
              <li key={s} className="flex gap-3">
                <span className="grid size-7 shrink-0 place-items-center rounded-full bg-green-ink text-sm font-bold text-paper">{i + 1}</span>
                <span className="text-ink">{s}</span>
              </li>
            ))}
          </ol>
          <a
            href={WA_LINK}
            target="_blank"
            rel="noreferrer"
            className="mt-4 inline-flex min-h-12 items-center gap-2 rounded-full bg-green-ink px-5 font-semibold text-paper no-underline"
          >
            <MessageCircle className="size-5" aria-hidden="true" />
            {x.open}
          </a>
          <p className="mt-2 font-mono text-sm text-ink-soft">
            {WA_NUMBER} · “{WA_JOIN}”
          </p>
        </div>

        <div className="rounded-2xl border border-rule bg-card p-5">
          <h2 className="text-lg font-bold">{x.use_t}</h2>
          <ul className="mt-3 space-y-4">
            {x.use.map(([h, b], i) => {
              const Icon = [Mic, ImageIcon, MessageCircle][i];
              return (
                <li key={h} className="flex gap-3">
                  <Icon className="mt-0.5 size-5 shrink-0 text-haldi" aria-hidden="true" />
                  <span>
                    <span className="block font-semibold">{h}</span>
                    <span className="block text-ink-soft">{b}</span>
                  </span>
                </li>
              );
            })}
          </ul>
        </div>
      </div>

      {/* Operator panel */}
      <div className="mt-8 rounded-2xl border-2 border-haldi/60 bg-card p-5">
        <h2 className="flex items-center gap-2 text-lg font-bold">
          <ShieldCheck className="size-5" aria-hidden="true" />
          {x.admin_t}
        </h2>

        {!admin ? (
          <>
            <p className="mt-1 text-ink-soft">{x.admin_lead}</p>
            <form
              className="mt-3 flex max-w-md flex-col gap-2 sm:flex-row"
              onSubmit={(e) => {
                e.preventDefault();
                if (pin) void call({ action: "status" });
              }}
            >
              <label className="sr-only" htmlFor="wa-pin">
                {x.pin}
              </label>
              <div className="flex min-w-0 flex-1 items-center gap-2 rounded-xl border border-rule bg-paper px-3">
                <KeyRound className="size-4 text-ink-soft" aria-hidden="true" />
                <input
                  id="wa-pin"
                  type="password"
                  autoComplete="off"
                  placeholder={x.pin}
                  value={pin}
                  onChange={(e) => setPin(e.target.value)}
                  className="min-h-12 w-full min-w-0 bg-transparent outline-none"
                />
              </div>
              <button type="submit" disabled={busy || !pin} className="min-h-12 shrink-0 rounded-xl bg-ink px-5 font-semibold text-paper disabled:opacity-50">
                {x.unlock}
              </button>
            </form>
          </>
        ) : (
          <div className="mt-4 grid gap-6 md:grid-cols-2">
            <div>
              <label className="flex cursor-pointer items-center justify-between gap-4 rounded-xl border border-rule bg-paper p-4">
                <span className="font-semibold">{x.toggle}</span>
                <button
                  type="button"
                  role="switch"
                  aria-label={x.toggle}
                  aria-checked={admin.enabled}
                  disabled={busy}
                  onClick={() => void call({ action: "toggle", enabled: !admin.enabled })}
                  className={cn("relative h-8 w-14 shrink-0 rounded-full transition-colors", admin.enabled ? "bg-green-ink" : "bg-rule")}
                >
                  <span className={cn("absolute top-1 size-6 rounded-full bg-white shadow transition-all", admin.enabled ? "left-7" : "left-1")} />
                </button>
              </label>
              <p className="mt-2 text-sm text-ink-soft">{x.toggle_help}</p>

              <h3 className="mt-5 font-semibold">{x.reg_t}</h3>
              <form
                className="mt-2 flex flex-col gap-2 sm:flex-row"
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (!num.trim()) return;
                  if (await call({ action: "add", number: num })) {
                    setNum("");
                    setMsg({ ok: true, text: x.added });
                  }
                }}
              >
                <label className="sr-only" htmlFor="wa-num">
                  {x.reg_ph}
                </label>
                <div className="flex min-w-0 flex-1 items-center gap-2 rounded-xl border border-rule bg-paper px-3">
                  <span className="text-ink-soft">+91</span>
                  <input
                    id="wa-num"
                    inputMode="tel"
                    autoComplete="off"
                    placeholder={x.reg_ph}
                    value={num}
                    onChange={(e) => setNum(e.target.value)}
                    className="min-h-12 w-full min-w-0 bg-transparent outline-none"
                  />
                </div>
                <button type="submit" disabled={busy} className="inline-flex min-h-12 shrink-0 items-center justify-center gap-1 rounded-xl bg-haldi px-4 font-semibold text-haldi-ink disabled:opacity-50">
                  <Plus className="size-4" aria-hidden="true" />
                  {x.reg}
                </button>
              </form>
            </div>

            <div>
              <h3 className="font-semibold">
                {x.list_t} ({admin.count})
              </h3>
              {admin.numbers.length === 0 ? (
                <p className="mt-2 text-ink-soft">{x.none}</p>
              ) : (
                <ul className="mt-2 max-h-64 divide-y divide-rule overflow-auto rounded-xl border border-rule">
                  {admin.numbers.map((n) => (
                    <li key={n.id} className="flex items-center justify-between px-3 py-2">
                      <span className="whitespace-nowrap font-mono">{n.masked}</span>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void call({ action: "remove", id: n.id })}
                        className="inline-flex items-center gap-1 rounded-full px-3 py-1 text-sm text-laterite hover:bg-laterite/10"
                      >
                        <Trash2 className="size-4" aria-hidden="true" />
                        {x.remove}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
        {msg && <p className={cn("mt-3 font-semibold", msg.ok ? "text-green-ink" : "text-laterite")}>{msg.text}</p>}
        <p className="mt-4 text-sm text-ink-soft">{x.note}</p>
      </div>
    </section>
  );
}
