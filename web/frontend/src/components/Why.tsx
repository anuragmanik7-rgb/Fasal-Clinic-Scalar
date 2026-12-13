// "Why Fasal Clinic": the whole story on one page, for anyone who wants the detail.
// Every section: 3–4 summary lines, something to play with, and "Full details" to expand.
import { ChevronDown, Pause, Play, RotateCcw, Search, Sparkles, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode, type RefObject } from "react";
import { cn } from "@/lib/utils";

/* ── sources: every figure on this page links to one of these ──────── */
const SOURCES: { pub: string; title: string; url: string }[] = [
  { pub: "J-PAL", title: "Mobile phone-based extension services and agricultural advice for cotton farmers in Gujarat (Avaaj Otalo, 2011–15)", url: "https://www.povertyactionlab.org/evaluation/mobile-phone-based-extension-services-and-agricultural-advice-cotton-farmers-gujarat" },
  { pub: "Precision Development (PxD)", title: "Impact study of a digital extension platform (Ama Krushi, Odisha, 2021–22)", url: "https://registry.precisiondev.org/registry_entry/impact-evaluation-of-digital-extension-platform/" },
  { pub: "VoxDev", title: "Customised agricultural advice at scale: how digital extension helps Indian farmers", url: "https://voxdev.org/topic/agriculture/customised-agricultural-advice-scale-how-digital-extension-helps-indian-farmers" },
  { pub: "PIB / MoSPI", title: "Press release: Comprehensive Modular Survey, Telecom, rural household and individual access (2025)", url: "https://pib.gov.in/PressReleseDetailm.aspx?PRID=2132330" },
  { pub: "MoSPI", title: "Comprehensive Modular Survey: Telecom, report (2025)", url: "https://www.mospi.gov.in/sites/default/files/publication_reports/CMST_report_m.pdf" },
  { pub: "IAMAI and Kantar", title: "Internet in India report 2024", url: "https://www.iamai.in/sites/default/files/research/Kantar_%20IAMAI%20report_2024_.pdf" },
  { pub: "PIB", title: "Press release: Kisan Call Centre calls answered, FY19–FY21", url: "https://pib.gov.in/PressReleaseIframePage.aspx?PRID=1741969" },
  { pub: "BigHaat", title: "Kisan Call Centre 1800-180-1551: free farm advice in your language", url: "https://www.bighaat.com/kisan-vedika/blogs/kisan-call-centre-1800-180-1551-free-farm-advice-in-your-language-focus" },
  { pub: "Department of Agriculture & Farmers Welfare", title: "Kisan Call Centre: about us", url: "https://www.dackkms.gov.in/account/aboutus.aspx" },
  { pub: "PIB", title: "Press release: Kisan e-Mitra voice assistant queries and languages (2025)", url: "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2117392" },
  { pub: "Business Standard", title: "India's cropped area, women's land ownership rise in agriculture census (draft, 2021–22)", url: "https://www.business-standard.com/industry/agriculture/india-s-cropped-area-women-s-land-ownership-rise-in-agriculture-census-126120900443_1.html" },
  { pub: "The Week (wire)", title: "Agri census shows farmland, irrigation, women's land ownership up; holdings shrink; ministry says report is a draft (2026)", url: "https://www.theweek.in/wire-updates/business/2026/12/09/agri-census-shows-farmland-irrigation-women-s-land-ownership-up-holdings-shrink-min-says-report-is-a-draft.amp.html" },
  { pub: "Lok Sabha (sansad.in)", title: "Unstarred question AU2804: all-India mandi averages for 2025 versus MSP 2025–26", url: "https://sansad.in/getFile/loksabhaquestions/annex/187/AU2804_5Q9ywE.pdf" },
  { pub: "Lok Sabha (sansad.in)", title: "Starred question AS25: PMFBY loss intimation within 72 hours, helpline 14447 and pending claims", url: "https://sansad.in/getFile/lsapps/loksabhaquestions/annex/188/AS25_tpFUNy.pdf?source=lsapps" },
  { pub: "PIB", title: "Press release: PMFBY insured and paid applications through Rabi 2025–26", url: "https://pib.gov.in/PressReleasePage.aspx?PRID=2304549" },
  { pub: "Lok Sabha (sansad.in)", title: "Unstarred question AU4292: PMFBY claims generated and paid (to 30 June 2025)", url: "https://sansad.in/getFile/loksabhaquestions/annex/185/AU4292_DJZRv9.pdf" },
  { pub: "The Hindu BusinessLine", title: "Digital Green launches upgraded version of FarmerChat app", url: "https://www.thehindubusinessline.com/economy/agri-business/digital-green-launches-upgraded-version-of-farmerchat-app/article71301427.ece" },
  { pub: "PIB", title: "Press release: Bharat VISTAAR farmer advisory service (helpline 155261)", url: "https://pib.gov.in/PressReleasePage.aspx?PRID=2239788" },
  { pub: "PIB", title: "Press release: MahaVISTAAR and BHASHINI agreement for Marathi, Bhilli and English (2026)", url: "https://www.pib.gov.in/PressReleseDetailm.aspx?PRID=2348873&lang=2&reg=48" },
  { pub: "KhetiSaathi", title: "KhetiSaathi: WhatsApp voice farm assistant (company website)", url: "https://www.khetisaathi.in/" },
  { pub: "arXiv", title: "Voice of India: a telephone speech recognition benchmark across 15 Indian languages (2026)", url: "https://arxiv.org/html/2604.19151" },
  { pub: "arXiv", title: "Speech recognition on Farmer.Chat farm recordings, Hindi and Telugu (2026)", url: "https://arxiv.org/html/2602.03868v2" },
  { pub: "arXiv", title: "Missing mandi price reports in selected Assam market panels (2026)", url: "https://arxiv.org/html/2610.39949v1" },
  { pub: "PMC (NCBI)", title: "Using deep learning for image-based plant disease detection (PlantVillage)", url: "http://www.ncbi.nlm.nih.gov/pmc/articles/PMC5032846" },
  { pub: "arXiv", title: "PlantDoc: a dataset for visual plant disease detection (2019)", url: "https://arxiv.org/html/1911.10317v1" },
  { pub: "PIB", title: "Press release: Tele-MANAS 24-hour tele mental health helpline 14416", url: "https://pib.gov.in/PressReleseDetailm.aspx?PRID=1866498" },
  { pub: "PIB", title: "Press release: Namo Drone Didi, drones for women's self-help groups (FY24–26)", url: "https://pib.gov.in/PressReleasePage.aspx?PRID=2149706" },
  { pub: "PIB", title: "Press release: 10,000 FPO scheme, farmer registrations (January 2026)", url: "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2224592&reg=3&lang=1" },
  { pub: "Lok Sabha (sansad.in)", title: "Unstarred question AU2441: Kisan Call Centre expenditure and calls", url: "https://sansad.in/getFile/loksabhaquestions/annex/176/AU2441.pdf" },
  { pub: "Google Next Billion Users", title: "Voice playbook: designing voice interfaces for new internet users", url: "https://static.googleusercontent.com/media/nextbillionusers.google/en//tools/voice-playbook.pdf" },
  { pub: "IDinsight", title: "When is the best time to send IVR and SMS messages to farmers?", url: "https://www.idinsight.org/article/when-is-the-best-time-to-send-ivr-and-sms-messages-to-farmers/" },
  { pub: "GSMA", title: "IFFCO Kisan agricultural app: case study (2016)", url: "https://www.gsma.com/solutions-and-impact/connectivity-for-good/mobile-for-development/wp-content/uploads/2016/10/IFFCO-Kisan-Agricultural-App" },
  { pub: "PIB", title: "Press release: Krishi Sakhi certification (2024)", url: "https://pib.gov.in/PressReleseDetailm.aspx?PRID=2026015" },
  { pub: "World Bank", title: "Randomized trial of Reuters Market Light SMS price information in 100 Maharashtra villages", url: "https://openknowledge.worldbank.org/server/api/core/bitstreams/8c37abc7-12bc-5f9b-b24b-ed217ea7221c/content" },
  { pub: "Directorate of Plant Protection, Quarantine & Storage (PPQS)", title: "List of pesticides banned, refused registration and restricted in use", url: "https://ppqs.gov.in/sites/default/files/list_of_pesticides_which_are_banned_refused_registration_and_restricted_in_use_0.pdf" },
  { pub: "OpenAI", title: "API pricing", url: "https://platform.openai.com/docs/pricing.md" },
  { pub: "Ministry of Home Affairs", title: "Emergency Response Support System (112)", url: "https://www.mha.gov.in/emergency-response-support-system-erss" },
  { pub: "Inc42", title: "Agritech startup BharatAgri shuts operations due to funding crunch (2025)", url: "https://inc42.com/buzz/agritech-startup-bharatagri-shuts-operations-due-to-funding-crunch/" },
  { pub: "Society of Extension Education (SEEA)", title: "Punjab KVK survey of farmers' social media preferences (2025)", url: "https://api.seea.org.in/uploads/pdf/2026-90916.pdf" },
  { pub: "NITI Aayog Frontier Tech Hub", title: "Retrieval-grounded AI advisory: bringing voice-first crop guidance to over a million Indian farmers", url: "https://frontiertech.niti.gov.in/story/retrieval-grounded-ai-advisory-bringing-voice-first-crop-guidance-to-over-a-million-indian-farmers/" },
  { pub: "PIB", title: "Press release: rural power supply hours (2025)", url: "https://pib.gov.in/PressReleseDetail.aspx?PRID=2105394" },
  { pub: "ICAR (Indian Journal of Extension Education)", title: "Study of pesticide use among 100 vegetable-growing households in Rajasthan", url: "https://epubs.icar.org.in/index.php/IJEE/article/download/119141/45826/465625" },
  { pub: "Department of Agriculture, Government of Odisha", title: "Ama Krushi request for proposal (mobile farm extension operator)", url: "https://agri.odisha.gov.in/sites/default/files/2022-03/Ama%20Krushi%20RFP%20OCAC_final.pdf" },
  { pub: "IRRI (International Rice Research Institute)", title: "Farmer survey, Odisha: WhatsApp is farmers' favourite digital channel", url: "https://www.irri.org/" },
];
function Src({ n }: { n: number | number[] }) {
  const ns = Array.isArray(n) ? n : [n];
  return (
    <span className="whitespace-nowrap text-[0.78em] font-semibold text-ink-soft">
      {" "}[
      {ns.map((k, i) => (
        <span key={k}>
          {i > 0 && ", "}
          <a href={SOURCES[k - 1].url} target="_blank" rel="noreferrer" title={`${SOURCES[k - 1].pub}: ${SOURCES[k - 1].title}`} className="text-green-ink underline decoration-dotted underline-offset-2 hover:text-haldi">
            S{k}
          </a>
        </span>
      ))}
      ]
    </span>
  );
}

/* ── topic tags (internal grouping only, never shown) ───────────────── */
type Crit = "depth" | "reliab" | "voice" | "fit" | "market" | "edge" | "tech" | "risk";

/* ── a section: summary up front, details behind a tap ───────────────── */
function Sec(props: { id: string; n: string; kicker: string; title: string; tags: Crit[]; lit: Crit | null; summary: ReactNode[]; children?: ReactNode; details?: ReactNode; openLabel?: string; closeLabel?: string }) {
  const [open, setOpen] = useState(false);
  const on = false;
  const dim = false;
  return (
    <section
      id={`why-${props.id}`}
      className={cn(
        "scroll-mt-28 rounded-xl border bg-card p-5 transition-all duration-500 md:p-7",
        on ? "border-haldi shadow-[0_0_0_3px_rgba(217,154,0,.35)]" : "border-rule",
        dim && "opacity-40",
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="grid size-8 place-items-center rounded-full bg-ink text-[13px] font-bold text-paper">{props.n}</span>
        <span className="t-label font-semibold uppercase tracking-wide text-haldi">{props.kicker}</span>
      </div>
      <h2 className="t-h2 mt-3">{props.title}</h2>
      <ul className="mt-3 flex flex-col gap-1.5">
        {props.summary.map((s, i) => (
          <li key={i} className="flex gap-2.5 leading-snug">
            <span className="mt-[8px] size-2 shrink-0 rounded-full bg-haldi" aria-hidden="true" />
            <span>{s}</span>
          </li>
        ))}
      </ul>
      {props.children && <div className="mt-5">{props.children}</div>}
      {props.details && (
        <>
          <button type="button" className="btn btn-line mt-5" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
            <span>{open ? (props.closeLabel ?? "Hide the details") : (props.openLabel ?? "Full details")}</span>
            <ChevronDown className={cn("size-5 transition-transform", open && "rotate-180")} aria-hidden="true" />
          </button>
          {open && <div className="fade-in mt-4 border-t border-rule pt-4 text-[16px] leading-relaxed [&_b]:font-semibold [&_li]:mt-1.5 [&_p]:mt-2 [&_ul]:ml-5 [&_ul]:list-disc">{props.details}</div>}
        </>
      )}
    </section>
  );
}

/* ── 1. the pipeline player ──────────────────────────────────────────── */
const STAGES = [
  { e: "🎙️", t: "Speak", at: 0, s: "The page opens listening. Or send a WhatsApp voice note.", d: "No button to find, no form. The mic starts as soon as the page shows; on WhatsApp the farmer just holds the mic and talks. Typing is there at the bottom, never in the way." },
  { e: "👂", t: "Hear", at: 0.9, s: "gpt-4o-mini-transcribe turns speech into words; a Whisper check names the language.", d: "If the speech service fails, the browser's own speech recognition takes over; if that fails, the text box. The detected language decides the reply language, so a Kannada question gets a Kannada answer even if the screen is in Hindi." },
  { e: "🧠", t: "Understand", at: 1.8, s: "Rules in 7 languages catch the common asks first; gpt-4o-mini handles the rest as checked data.", d: "The model only fills a typed form (crop, place, intent, offer price). It never writes numbers. If the model is down, the rules alone still route the question and answer from fixed templates." },
  { e: "📊", t: "Compute", at: 2.6, s: "Live AGMARKNET mandi prices, MSP, Open-Meteo weather, our own leaf model.", d: "Prices, MSP, distances, deadlines and rain chances are computed by code from live data. No price is stored: if today's mandi has no report, we use nearby mandis, then the state, then the all-India average, and say which." },
  { e: "🛡️", t: "Check", at: 3.4, s: "No new numbers, label dose only, banned chemicals refused, crisis words caught.", d: "Every reply is checked: any number not in the computed data is removed; spray advice is limited to the label dose; banned chemicals are refused; words of distress switch to a fixed human-written script with Tele-MANAS 14416, never AI." },
  { e: "🔊", t: "Speak back", at: 4.2, s: "A short answer, spoken in the farmer's language, with a card to keep.", d: "Google voice (gTTS) speaks it; OpenAI speech is the backup; text on screen is the last resort. The farmer can talk over the reply to interrupt, and the mic opens again for the next question." },
];
function Pipeline() {
  const [cur, setCur] = useState(0);
  const [play, setPlay] = useState(false);
  useEffect(() => {
    if (!play) return;
    const id = window.setInterval(() => setCur((c) => (c + 1) % STAGES.length), 1600);
    return () => window.clearInterval(id);
  }, [play]);
  const s = STAGES[cur];
  return (
    <div>
      <div className="flex items-center gap-2">
        <button type="button" className="btn bg-haldi px-4 text-haldi-ink" onClick={() => setPlay((p) => !p)}>
          {play ? <Pause className="size-5" aria-hidden="true" /> : <Play className="size-5" aria-hidden="true" />}
          <span>{play ? "Pause" : "Play a question"}</span>
        </button>
        <span className="text-[15px] text-ink-soft">or tap any step</span>
      </div>
      <div className="relative mt-4 grid grid-cols-3 gap-2 md:grid-cols-6">
        {STAGES.map((x, i) => (
          <button
            key={x.t}
            type="button"
            onClick={() => {
              setPlay(false);
              setCur(i);
            }}
            className={cn(
              "relative rounded-lg border-2 p-3 text-center transition-all",
              i === cur ? "-translate-y-1 border-haldi bg-haldi/15 shadow-lg" : i < cur ? "border-green-ink/40 bg-green-ink/5" : "border-rule bg-paper",
            )}
          >
            <span className={cn("block text-3xl transition-transform", i === cur && "scale-125")}>{x.e}</span>
            <span className="mt-1 block font-semibold">{x.t}</span>
            <span className="block text-[12px] text-ink-soft">{x.at.toFixed(1)} s</span>
          </button>
        ))}
      </div>
      <div className="mt-3 h-2 overflow-hidden rounded-full bg-rule">
        <div className="h-full rounded-full bg-haldi transition-all duration-700" style={{ width: `${((cur + 1) / STAGES.length) * 100}%` }} />
      </div>
      <div key={cur} className="fade-in mt-4 rounded-lg border border-rule bg-paper p-4">
        <p className="font-semibold">
          {s.e} {s.t}: {s.s}
        </p>
        <p className="mt-2 text-ink-soft">{s.d}</p>
      </div>
      <p className="mt-2 text-[13px] text-ink-soft">Timings are an illustration of one answer; measured medians are 3.8–6 s depending on the language.</p>
    </div>
  );
}

/* ── 2. break-it simulator: fail any part, see what the farmer still gets ─ */
const PARTS = [
  { k: "stt", t: "OpenAI speech-to-text", ok: "gpt-4o-mini-transcribe hears the question", bad: "Browser speech recognition hears it instead; if that is missing too, the text box (Wispr Flow works there)" },
  { k: "llm", t: "gpt-4o-mini (understanding)", ok: "Rules first, then the model fills the form", bad: "Rules in 7 languages route the question alone and answer from fixed templates" },
  { k: "mandi", t: "AGMARKNET mandi feed", ok: "Today's price at the farmer's mandi", bad: "Nearby mandis → state average → all-India average, and the answer says which it used" },
  { k: "leaf", t: "Our leaf model is unsure", ok: "ViT diagnosis, and GPT-4o-mini vision must agree", bad: "If the two disagree or confidence is low: \"I'm not sure\" plus the KVK number. No guessed spray." },
  { k: "tts", t: "Google voice (gTTS)", ok: "The reply is spoken", bad: "OpenAI speech speaks it; if that fails too, the text and card stay on screen" },
  { k: "wx", t: "Open-Meteo weather", ok: "Rain and storm alerts for the district", bad: "The last cached forecast with its time, and a plain \"check again later\"" },
  { k: "wa", t: "WhatsApp", ok: "Voice note in, voice note back", bad: "The same brain on the web link; the Meta API directly is the next route" },
  { k: "crisis", t: "A farmer in distress", ok: "Normal answer", bad: "Never AI: a fixed human-written script and Tele-MANAS 14416, one tap to call" },
];
function BreakIt() {
  const [down, setDown] = useState<Record<string, boolean>>({});
  const n = Object.values(down).filter(Boolean).length;
  return (
    <div>
      <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
        {PARTS.map((p) => {
          const off = !!down[p.k];
          return (
            <button
              key={p.k}
              type="button"
              onClick={() => setDown((d) => ({ ...d, [p.k]: !d[p.k] }))}
              className={cn("flex items-start gap-3 rounded-lg border-2 p-3 text-left transition-colors", off ? "border-laterite bg-laterite/10" : "border-rule bg-paper hover:border-haldi")}
              aria-pressed={off}
            >
              <span className={cn("relative mt-0.5 h-6 w-11 shrink-0 rounded-full transition-colors", off ? "bg-laterite" : "bg-green-ink")}>
                <span className={cn("absolute top-0.5 size-5 rounded-full bg-paper shadow transition-all", off ? "left-0.5" : "left-[22px]")} />
              </span>
              <span className="min-w-0">
                <span className="block font-semibold">
                  {p.t} <span className={cn("ml-1 text-[12px] font-bold uppercase", off ? "text-laterite" : "text-green-ink")}>{off ? (p.k === "crisis" ? "triggered" : "down") : "working"}</span>
                </span>
                <span className="block text-[15px] leading-snug text-ink-soft">{off ? `↳ ${p.bad}` : p.ok}</span>
              </span>
            </button>
          );
        })}
      </div>
      <div className={cn("mt-4 flex flex-wrap items-center gap-3 rounded-lg p-4 font-semibold", n ? "bg-green-ink/10 text-green-ink" : "bg-paper")}>
        <span className="text-2xl">{n ? "✅" : "👆"}</span>
        <span className="min-w-0 flex-1">{n ? `${n} part${n > 1 ? "s" : ""} broken, and the farmer still gets an answer, or an honest "not sure" with a number to call.` : "Tap any part to break it and watch the fallback take over."}</span>
        {n > 0 && (
          <button type="button" className="btn btn-quiet px-3" onClick={() => setDown({})}>
            <RotateCcw className="size-4" aria-hidden="true" /> Reset
          </button>
        )}
      </div>
    </div>
  );
}

/* ── 3. the three money moments, as real exchanges ───────────────────── */
const MOMENTS = [
  {
    k: "Sell",
    e: "💰",
    pain: <>Raipur paddy sold at ₹1,999 against an MSP of ₹2,369<Src n={13} />: ₹370 a quintal lost, about ₹7,400 on a 20-quintal sale (CEDA–AGMARKNET; the sale is an illustration). Across India in 2025, moong averaged ₹6,917 in mandis against an MSP of ₹8,768: ₹1,851 a quintal below<Src n={13} />.</>,
    q: "व्यापारी 2100 दे रहा है, सही है?",
    a: "MSP ₹2,369 है। ₹2,100 पर मत बेचिए। पास की मंडी ज़्यादा दे रही है, दूरी भी बताता हूँ।",
    how: "Offer price parsed from speech → live AGMARKNET price at nearby mandis → MSP → a verdict: sell, wait or go to the better mandi, with distance.",
  },
  {
    k: "Protect",
    e: "🍃",
    pain: <>Up to 40% of crop production is lost to pests and disease (FAO). A guess at the shop counter means the wrong, or a banned, chemical; one Rajasthan study counted 13–15 sprays per vegetable cycle<Src n={42} />.</>,
    q: "Photo of a tomato leaf: \"पत्ते पर भूरे धब्बे हैं\"",
    a: "Early blight is likely. Spray only at the label dose; remove the worst leaves. If it spreads, call the KVK.",
    how: "Our fine-tuned ViT (54 classes, 9 crops) → GPT-4o-mini vision second look → both must agree → label dose only → banned list checked.",
  },
  {
    k: "Recover",
    e: "⛈️",
    pain: <>PMFBY needs localized crop loss reported within 72 hours, on 14447 or the app<Src n={14} />. PMFBY has paid 26.33 crore applications, about ₹2.06 lakh crore<Src n={15} />, but forms and English calls stop farmers, and a late report puts the claim at risk.</>,
    q: "ओले से पूरी फसल खराब हो गई",
    a: "72 घंटे में 14447 पर बताइए। आपका दावा संदेश तैयार है: फसल, कारण, तारीख और जगह भर दी है।",
    how: "Weather confirms the storm → countdown starts → claim text pre-filled with crop, cause, date and GPS → 14447 in one tap → geo-tagged photo record.",
  },
];
function Moments() {
  const [i, setI] = useState(0);
  const m = MOMENTS[i];
  return (
    <div>
      <div className="flex gap-2" role="tablist">
        {MOMENTS.map((x, j) => (
          <button key={x.k} type="button" role="tab" aria-selected={i === j} onClick={() => setI(j)} className={cn("btn flex-1 justify-center", i === j ? "bg-ink text-paper" : "btn-line")}>
            <span>{x.e}</span> <span>{x.k}</span>
          </button>
        ))}
      </div>
      <div key={i} className="fade-in mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="rounded-lg bg-laterite/10 p-4">
          <p className="t-label font-semibold uppercase text-laterite">The pain today</p>
          <p className="mt-1 leading-snug">{m.pain}</p>
        </div>
        <div className="flex flex-col gap-2 rounded-lg bg-paper p-4">
          <p className="ml-auto max-w-[85%] rounded-2xl rounded-br-sm bg-ink px-3 py-2 text-paper">🎙️ {m.q}</p>
          <p className="max-w-[85%] rounded-2xl rounded-bl-sm border border-haldi bg-haldi/15 px-3 py-2">🔊 {m.a}</p>
        </div>
        <div className="rounded-lg border border-rule p-4 md:col-span-2">
          <p className="t-label font-semibold uppercase text-green-ink">What happens underneath</p>
          <p className="mt-1 leading-snug">{m.how}</p>
        </div>
      </div>
    </div>
  );
}

/* ── 4. competitor matrix ────────────────────────────────────────────── */
const COMP = ["Kisan Call Centre", "Kisan e-Mitra", "Bharat VISTAAR", "FarmerChat", "Plantix", "Fasal Clinic"];
const COMP_SRC: (number[] | null)[] = [[8, 9], [10], [18], [17, 40], null, null];
const US = COMP.length - 1;
const ROWS: { r: string; v: (string | boolean)[]; why: string }[] = [
  { r: "Voice in the farmer's language", v: ["22 languages, 6 AM–10 PM", "11 languages", "155261, Hindi and English at launch", true, false, "7 languages, 24×7"], why: "KCC is voice but only from 6 AM to 10 PM and on a queue; Bharat VISTAAR started in Hindi and English; Plantix is photo-first." },
  { r: "Is the trader's price fair?", v: ["Market queries", false, "Mandi prices, no verdict", "Planned", false, "Verdict + better mandi"], why: "Others give a price or plan to. We turn a spoken offer into a sell / wait / go-elsewhere verdict against live mandi prices and MSP, and say which price we used." },
  { r: "Leaf disease from a photo", v: ["Experts by phone", false, "Pest alerts (phased)", "Expert-reviewed", true, "Two AIs must agree"], why: "Lab-trained leaf models fall apart on field photos, so we refuse to guess when our model and a second AI disagree." },
  { r: "72-hour PMFBY claim", v: ["Scheme queries", "PMFBY questions", "Scheme information", false, false, "Pre-filled + 14447"], why: "Others answer questions about the scheme; we start the 72-hour countdown, pre-fill the report and hand off to 14447." },
  { r: "Crisis safety net", v: [false, false, false, false, false, "Tele-MANAS 14416"], why: "Distress words switch to a fixed human-written script with Tele-MANAS 14416, never AI." },
];
function Matrix() {
  const [hi, setHi] = useState<number | null>(null);
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] border-separate border-spacing-0 text-[15px]">
        <thead>
          <tr>
            <th className="p-2 text-left" />
            {COMP.map((c, j) => (
              <th key={c} className={cn("p-2 text-center text-[13px] font-semibold", j === US ? "rounded-t-lg bg-green-ink text-paper" : "text-ink-soft")}>
                {c}
                {COMP_SRC[j] && <Src n={COMP_SRC[j] as number[]} />}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ROWS.map((row, i) => (
            <tr key={row.r} onClick={() => setHi(hi === i ? null : i)} className={cn("cursor-pointer transition-colors", hi === i ? "bg-haldi/15" : "hover:bg-paper")}>
              <td className="border-t border-rule p-2 font-semibold">{row.r}</td>
              {row.v.map((v, j) => (
                <td key={j} className={cn("border-t border-rule p-2 text-center", j === US && "bg-green-ink/10 font-semibold text-green-ink")}>
                  {v === true ? <span className="text-green-ink">✓</span> : v === false ? <span className="text-ink-soft/60">–</span> : v}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-[13px] text-ink-soft">"–" means not found in the public material we reviewed, not proof that a product lacks it.</p>
      <p className="mt-3 min-h-[3em] rounded-lg bg-paper p-3 text-[15px]">{hi == null ? "👆 Tap a row to see why it matters." : `💡 ${ROWS[hi].why}`}</p>
    </div>
  );
}

/* ── 5. cost and scale calculator ────────────────────────────────────── */
const fmtCr = (rupees: number) => (rupees >= 1e7 ? `₹${(rupees / 1e7).toFixed(rupees >= 1e9 ? 0 : 1)} crore` : rupees >= 1e5 ? `₹${(rupees / 1e5).toFixed(1)} lakh` : `₹${Math.round(rupees).toLocaleString("en-IN")}`);
function Calculator() {
  const [farmers, setFarmers] = useState(100000);
  const [perMonth, setPerMonth] = useState(8);
  const [wa, setWa] = useState(30);
  const q = farmers * perMonth * 12;
  const cost = q * ((1 - wa / 100) * 0.1 + (wa / 100) * 1);
  const perFarmer = cost / farmers;
  const revenue = farmers * 99;
  return (
    <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
      <div className="flex flex-col gap-5">
        <label className="block">
          <span className="flex justify-between font-semibold">
            Farmers <span className="text-haldi">{farmers.toLocaleString("en-IN")}</span>
          </span>
          <input type="range" min={1000} max={10000000} step={1000} value={farmers} onChange={(e) => setFarmers(+e.target.value)} className="mt-2 w-full accent-[#D99A00]" />
        </label>
        <label className="block">
          <span className="flex justify-between font-semibold">
            Questions per farmer a month <span className="text-haldi">{perMonth}</span>
          </span>
          <input type="range" min={1} max={30} value={perMonth} onChange={(e) => setPerMonth(+e.target.value)} className="mt-2 w-full accent-[#D99A00]" />
        </label>
        <label className="block">
          <span className="flex justify-between font-semibold">
            Share asked on WhatsApp <span className="text-haldi">{wa}%</span>
          </span>
          <input type="range" min={0} max={100} value={wa} onChange={(e) => setWa(+e.target.value)} className="mt-2 w-full accent-[#D99A00]" />
        </label>
        <p className="text-[13px] text-ink-soft">Assumes ≈₹0.10 a question on the web and ≈₹1 a question in total on WhatsApp (AI + voice + message fees). Planning estimates, not quotes.</p>
      </div>
      <div className="grid grid-cols-2 gap-2">
        {[
          ["Questions a year", q.toLocaleString("en-IN"), "bg-paper"],
          ["Running cost a year", fmtCr(cost), "bg-laterite/10"],
          ["Cost per farmer a year", `₹${perFarmer.toFixed(0)}`, "bg-haldi/15"],
          ["If the state pays ₹99 / farmer", fmtCr(revenue), "bg-green-ink/10"],
        ].map(([k, v, c]) => (
          <div key={k} className={cn("rounded-lg p-3", c)}>
            <p className="text-[13px] text-ink-soft">{k}</p>
            <p className="mt-1 text-[22px] font-bold leading-tight">{v}</p>
          </div>
        ))}
        <p className={cn("col-span-2 rounded-lg p-3 font-semibold", perFarmer <= 99 ? "bg-green-ink/10 text-green-ink" : "bg-laterite/10 text-laterite")}>
          {perFarmer <= 99 ? `Covered: ₹${(99 - perFarmer).toFixed(0)} a farmer a year left over.` : "Above ₹99: shift more traffic to the web, route more questions through rules, or move to open Indic speech models."}
        </p>
      </div>
    </div>
  );
}

/* ── 6. market funnel ────────────────────────────────────────────────── */
const FUNNEL: { k: string; v: string; w: number; d: ReactNode }[] = [
  { k: "TAM", v: "16.8 crore", w: 100, d: <>Farm holdings in India, averaging 0.96 hectare (draft Agriculture Census 2021–22)<Src n={[11, 12]} />.</> },
  { k: "SAM", v: "14.9 crore", w: 88, d: <>Small and marginal holdings, 88.44%: our core user<Src n={11} />. They sell small lots, can't wait for prices and lose most from one wrong call.</> },
  { k: "Reach", v: "48.8 crore", w: 70, d: <>Rural Indians already online (IAMAI–Kantar 2024)<Src n={6} />. The phone is in the village; the help is not in their language.</> },
  { k: "Beachhead", v: "3 states", w: 40, d: "Chhattisgarh first (Raipur pilot, paddy, Chhattisgarhi), then Maharashtra and Karnataka." },
  { k: "First step", v: "1 district", w: 22, d: "Raipur with the state as sponsor; FPOs, KVKs and Drone Didis onboard village by village." },
];
function Funnel() {
  const [i, setI] = useState(1);
  return (
    <div>
      <div className="flex flex-col items-center gap-1.5">
        {FUNNEL.map((f, j) => (
          <button
            key={f.k}
            type="button"
            onClick={() => setI(j)}
            style={{ width: `${f.w}%` }}
            className={cn("flex min-w-[220px] items-center justify-between rounded-md px-4 py-2.5 text-left transition-all", j === i ? "scale-[1.02] bg-ink text-paper shadow-lg" : "bg-haldi/20 hover:bg-haldi/35")}
          >
            <span className="font-semibold">{f.k}</span>
            <span className="text-[20px] font-bold">{f.v}</span>
          </button>
        ))}
      </div>
      <p key={i} className="fade-in mt-3 rounded-lg bg-paper p-3">
        {FUNNEL[i].d}
      </p>
    </div>
  );
}

/* ── 7. proof: count up when seen ────────────────────────────────────── */
function useSeen<T extends Element>(): [RefObject<T | null>, boolean] {
  const ref = useRef<T>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => e.isIntersecting && setSeen(true), { threshold: 0.3 });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return [ref, seen];
}
function Count({ to, seen, suffix = "" }: { to: number; seen: boolean; suffix?: string }) {
  const [v, setV] = useState(0);
  useEffect(() => {
    if (!seen) return;
    let f = 0;
    const id = window.setInterval(() => {
      f++;
      setV(Math.round((to * f) / 30));
      if (f >= 30) window.clearInterval(id);
    }, 30);
    return () => window.clearInterval(id);
  }, [seen, to]);
  return (
    <>
      {v}
      {suffix}
    </>
  );
}
function Proof() {
  const [ref, seen] = useSeen<HTMLDivElement>();
  return (
    <div ref={ref} className="grid grid-cols-2 gap-2 md:grid-cols-5">
      {[
        [<><Count to={42} seen={seen} />/42</>, "core farmer questions passed, 7 languages"],
        ["3.8–6 s", "median time to a spoken answer"],
        [<Count to={279} seen={seen} />, "automated tests passing"],
        [<Count to={161} seen={seen} />, "off-script edge cases run on the live site"],
        ["24×7", "always-on link, web + WhatsApp"],
      ].map(([v, l], i) => (
        <div key={i} className="rounded-lg border-t-4 border-haldi bg-paper p-3">
          <p className="text-[28px] font-bold leading-tight">{v}</p>
          <p className="text-[14px] leading-snug text-ink-soft">{l}</p>
        </div>
      ))}
    </div>
  );
}

/* ── 8. risks: tap to see the answer ─────────────────────────────────── */
const RISKS: { r: string; lvl: string; m: ReactNode }[] = [
  { r: "Wrong advice harms a crop", lvl: "High impact", m: <>Numbers come only from computed data; spray limited to the label dose; banned list<Src n={35} />; two AIs must agree on a leaf, or we say "not sure" and give the KVK number. Leaf models that reach 99.35% in the lab fell to about 31% on outside photos<Src n={24} />.</> },
  { r: "Speech misheard in a dialect or noisy field", lvl: "Likely", m: <>The heard words are shown before the answer; the farmer can talk over the reply to correct it. On a public phone-audio benchmark our current transcriber had a 97.5 word error rate in Kannada, against 16.3 for an Indic model<Src n={21} />, so Bhashini or Sarvam for dialect audio is on the 90-day plan.</> },
  { r: "An AI or data provider goes down or raises prices", lvl: "Likely", m: <>Every service has a fallback (see "Break it" above) and sits behind one setting; the Docker image runs on any cloud. AI cost is about ₹0.10 a question with room to cut.</> },
  { r: "Mandi has no report today", lvl: "Common", m: <>Nearby mandis → state average → all-India average → MSP + Kisan Call Centre, always saying which. Gaps are normal: 69.3% of market-weeks had no report in one Assam study<Src n={23} />.</> },
  { r: "Farmers don't trust a new app", lvl: "Adoption", m: <>No app: WhatsApp they already use; nearly 80% of one farm app's users churned within two months<Src n={32} />. Neutral: we never sell inputs. Introduced in person by FPOs, KVKs and Drone Didis. The Raipur pilot farmers were very happy with the results.</> },
  { r: "The government is slow to pay", lvl: "Business", m: <>Start as a line item next to the drone in one district, not a new scheme; Odisha has already tendered for an operator to run its voice farm-advice service<Src n={43} />. Insurers later pay per claim filed, since geo-tagged records make surveys cheaper.</> },
  { r: "The pilot runs out of money", lvl: "Business", m: <>BharatAgri shut in 2025 when overheads outran funding<Src n={38} />. Human review and language upkeep are priced into every contract, and unpaid deployments are capped.</> },
  { r: "Farmer data and privacy", lvl: "Compliance", m: <>No sign-up, no name needed. Phones are often shared (only 48.4% of rural women own one<Src n={4} />), so nothing sensitive is sent without agreement. A consent line and retention policy (DPDP Act) are in the next 30 days.</> },
  { r: "A farmer in distress", lvl: "Life safety", m: <>Distress words skip the AI entirely: a fixed human-written script and Tele-MANAS 14416, open 24 hours<Src n={26} />, one tap to call; 112 for immediate danger<Src n={37} />.</> },
];
function Risks() {
  const [open, setOpen] = useState<number | null>(null);
  return (
    <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
      {RISKS.map((x, i) => (
        <div key={x.r} className={cn("rounded-lg border-2 transition-all", open === i ? "border-green-ink bg-green-ink/10" : "border-rule bg-paper hover:border-laterite")}>
          <button type="button" aria-expanded={open === i} onClick={() => setOpen(open === i ? null : i)} className="flex w-full items-start gap-2 p-3 pb-2 text-left">
            <span className="text-xl">{open === i ? "🛡️" : "⚠️"}</span>
            <span className="min-w-0 flex-1">
              <span className="block font-semibold">{x.r}</span>
              <span className="text-[12px] font-bold uppercase text-laterite">{x.lvl}</span>
              {open !== i && <span className="block text-[14px] text-ink-soft">Tap for how we handle it</span>}
            </span>
          </button>
          {open === i && <p className="fade-in px-3 pb-3 pl-11 leading-snug">{x.m}</p>}
        </div>
      ))}
    </div>
  );
}

/* ── 9. roadmap ──────────────────────────────────────────────────────── */
const ROAD = [
  { k: "Done", items: ["Live 24×7 on the web and WhatsApp", "7 spoken languages, 11 on screen", "Small pilot with 2–3 farmers in Raipur: very happy with the results", "42/42 eval, 279 tests, 161 edge cases"] },
  { k: "30 days", items: ["Partner with government programmes: Namo Drone Didi, KVKs, FPOs", "SMS and IVR for feature phones", "Consent line and retention policy (DPDP)", "Daily price alert for the farmer's crop"] },
  { k: "90 days", items: ["Drone spray plan: which field, which chemical, how much", "Claim sent straight to the insurer", "Bhashini or Sarvam for noisy dialect audio", "More crops in the leaf model (rice, cotton, chilli)"] },
  { k: "12 months", items: ["Village disease-outbreak map for the state", "Soil-health card and scheme eligibility by voice", "Sell-or-store advice using warehouse receipts", "10 states, 12 languages, FPO dashboards"] },
];
function Roadmap() {
  const [i, setI] = useState(0);
  return (
    <div>
      <div className="relative flex justify-between">
        <div className="absolute inset-x-4 top-4 h-1 rounded bg-rule" />
        <div className="absolute left-4 top-4 h-1 rounded bg-haldi transition-all duration-500" style={{ width: `calc(${(i / (ROAD.length - 1)) * 100}% - ${(i / (ROAD.length - 1)) * 2}rem)` }} />
        {ROAD.map((r, j) => (
          <button key={r.k} type="button" onClick={() => setI(j)} className="relative z-10 flex flex-col items-center gap-1">
            <span className={cn("grid size-9 place-items-center rounded-full border-4 font-bold transition-all", j <= i ? "border-haldi bg-haldi text-haldi-ink" : "border-rule bg-paper")}>{j + 1}</span>
            <span className={cn("text-[14px]", j === i ? "font-bold" : "text-ink-soft")}>{r.k}</span>
          </button>
        ))}
      </div>
      <ul key={i} className="fade-in mt-4 grid grid-cols-1 gap-2 md:grid-cols-2">
        {ROAD[i].items.map((x) => (
          <li key={x} className="rounded-lg bg-paper p-3 font-medium">
            {i === 0 ? "✅ " : "→ "}
            {x}
          </li>
        ))}
      </ul>
    </div>
  );
}

/* ── 10. FAQ with search ─────────────────────────────────────────────── */
const FAQ: [string, string, number[]?][] = [
  ["Isn't this just a wrapper on ChatGPT?", "No. The model only fills a typed form. Prices, MSP, distances, deadlines and weather are computed by our code from live government and weather data; the leaf diagnosis is our own fine-tuned model; replies pass number, dose, banned-chemical and crisis checks. Switch the model off and the rules still answer."],
  ["Why voice and not an app with buttons?", "Farmers already ask by voice: the Kisan Call Centre answered 54.7 lakh calls in FY21, but only from 6 AM to 10 PM. When Gujarat farmers were offered a voice advice line, 90% used it over two years, and in Odisha two-way voice advice raised rice yields by 1.7%. WhatsApp is farmers' favourite digital channel (IRRI farmer survey, Odisha). Hands are muddy in the field, and typing Kannada or Marathi is slow even for those who can.", [7, 8, 1, 2, 44]],
  ["Which languages?", "Spoken: Hindi, English, Chhattisgarhi, Marathi, Kannada, Telugu and Tamil. The screen is in 11. Say \"तमिल में बोलो\" and every reply after that is in Tamil."],
  ["How fast is it?", "Median 3.8–4.7 s for Hindi, English and Chhattisgarhi; 5.0–5.4 s for Marathi and Kannada; 5.5–6.0 s for Telugu and Tamil, measured on the live site. On WhatsApp the farmer gets a \"please wait\" at once and the answer in 30–50 s."],
  ["What if the internet is weak?", "A WhatsApp voice note is small and sent when the signal comes back. Rural power averaged 22.6 hours a day in 2025 and 83.3% of rural households have internet at home, so gaps are short but real. SMS and IVR for feature phones are on the 30-day plan.", [41, 4]],
  ["Who pays?", "The state agriculture department, as a line item next to the Namo Drone Didi programme (₹1,261 crore for 15,000 drones over FY24–26): we're the decision layer that tells each drone what to spray. Odisha has already tendered for an operator to run its voice farm-advice service. Later, insurers per claim filed. Farmers never pay.", [27, 43]],
  ["How much does it cost to run?", "About ₹0.10 a question on the web, about ₹1 on WhatsApp in total, about ₹75 a farmer a year at scale (planning estimates). For comparison, the Kisan Call Centre cost about ₹72 per call answered in FY21, and FarmerChat reports ₹33 per farmer a year. Use the calculator above.", [29, 17]],
  ["What's the moat?", "Voice alone isn't: Bharat VISTAAR and MahaVISTAAR now offer voice too. Our edge is the whole decision in one conversation: a verdict on the trader's offer, a refusal when the leaf is uncertain, a 72-hour loss report with the 14447 handoff, and a crisis route. Under it: grounded numbers, safety gates, a village-level outcome record and a neutral, government-paid channel that never sells inputs.", [18, 19]],
  ["How do you know it works?", "42/42 core questions across 7 languages, 279 automated tests, 161 off-script edge cases run on the live site, and a small Raipur pilot with 2–3 farmers who were very happy with the results."],
  ["What does it not do yet?", "The eval questions were typed, so speech recognition comes on top; the leaf model is best on its 9 crops (tomato, potato, maize, wheat, sugarcane, ragi, capsicum, grape, apple) and says \"not sure\" outside them."],
  ["How do you stop wrong pesticide advice?", "Label dose only, never a stronger mix; the government's banned and restricted list; a diagnosis only when our model and a second AI agree; otherwise \"not sure\" and the KVK number. A second check matters because a leaf model that reached 99.35% in the lab fell to about 31% on outside photos.", [35, 24]],
  ["How does the crop-loss claim work?", "Say the crop was hit by hail or flood: the 72-hour PMFBY countdown starts, the claim text is pre-filled with crop, cause, date and location, 14447 is one tap away, and a geo-tagged photo record is kept."],
  ["What's built by you vs. an API?", "Ours: language rules in 7 languages, intent and slot logic, the mandi fallback chain, MSP and verdict logic, the fine-tuned leaf model, the two-AI agreement gate, safety checks, the claim flow, WhatsApp language routing and the voice-first UI. APIs: speech-to-text, gpt-4o-mini, text-to-speech, data.gov.in, Open-Meteo, WhatsApp messaging."],
  ["Where does it run?", "Google Cloud Run in Mumbai (asia-south1), one instance always warm. Keys live in Secret Manager. The Docker image runs on any cloud."],
];
function Faq() {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<number | null>(0);
  const list = useMemo(() => FAQ.map((f, i) => [f, i] as const).filter(([f]) => (f[0] + f[1]).toLowerCase().includes(q.toLowerCase())), [q]);
  return (
    <div>
      <label className="relative block">
        <Search className="absolute left-3 top-1/2 size-5 -translate-y-1/2 text-ink-soft" aria-hidden="true" />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search any question: cost, moat, languages, safety…" className="field w-full pl-10" />
        {q && (
          <button type="button" className="absolute right-3 top-1/2 -translate-y-1/2" onClick={() => setQ("")} aria-label="Clear">
            <X className="size-5" aria-hidden="true" />
          </button>
        )}
      </label>
      <ul className="mt-3 flex flex-col gap-2">
        {list.map(([f, i]) => (
          <li key={i} className="rounded-lg border border-rule bg-paper">
            <button type="button" className="flex w-full items-center gap-2 p-3 text-left font-semibold" aria-expanded={open === i} onClick={() => setOpen(open === i ? null : i)}>
              <span className="min-w-0 flex-1">{f[0]}</span>
              <ChevronDown className={cn("size-5 shrink-0 transition-transform", open === i && "rotate-180")} aria-hidden="true" />
            </button>
            {open === i && (
              <p className="fade-in px-3 pb-3 leading-relaxed">
                {f[1]}
                {f[2] && <Src n={f[2]} />}
              </p>
            )}
          </li>
        ))}
        {!list.length && <li className="p-3 text-ink-soft">Nothing matches. Try "cost", "voice" or "risk".</li>}
      </ul>
    </div>
  );
}

const TOPICS: [string, string][] = [
  ["problem", "The problem"], ["voice", "Why voice"], ["how", "How it works"], ["fallbacks", "Never fails silent"], ["proof", "It works today"],
  ["market", "Who it's for"], ["cost", "Cost"], ["compete", "Why us"], ["risks", "Risks"], ["road", "Roadmap"], ["faq", "Questions"], ["sources", "Sources"],
];

/* ── the page ────────────────────────────────────────────────────────── */
export function WhySection({ headingRef, onTour }: { headingRef: RefObject<HTMLHeadingElement | null>; onTour: () => void }) {
  const lit: Crit | null = null;
  const T = (tags: Crit[], node: ReactNode) => (
    <div data-tags={tags.join(" ")} className="scroll-mt-40">
      {node}
    </div>
  );
  return (
    <div className="pb-16 pt-6 lg:pt-10" lang="en">
      {/* hero */}
      <div className="relative overflow-hidden rounded-xl bg-ink p-6 text-paper md:p-10">
        <div className="pointer-events-none absolute -right-16 -top-16 size-72 rounded-full bg-haldi/25 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-20 left-1/3 size-72 rounded-full bg-green-ink/40 blur-3xl" />
        <p className="t-label relative font-semibold uppercase tracking-wide text-haldi">Why Fasal Clinic</p>
        <h1 ref={headingRef} tabIndex={-1} className="t-display focus-quiet relative mt-2 max-w-[20ch]">
          Farmers don't type. They talk. So we built for talking.
        </h1>
        <p className="relative mt-4 max-w-[62ch] text-[19px] leading-snug opacity-90">
          A free voice assistant for India's small and marginal farmers, who hold 88% of the country's 16.8 crore farm holdings. Speak a problem in your own language and hear, in about 5 seconds, whether the trader's price is fair, what is wrong with the leaf and which spray is safe, and how to claim crop insurance before the 72 hours run out.
        </p>
        <p className="relative mt-2 text-[13px] opacity-75">Holdings: draft Agriculture Census 2021–22<Src n={11} />. Every figure on this page links to its source; the full list is at the end.</p>
        <div className="relative mt-5 flex flex-wrap gap-2">
          <button type="button" className="btn bg-haldi text-haldi-ink" onClick={onTour}>
            <Sparkles className="size-5" aria-hidden="true" /> Take the guided tour
          </button>
          <a href="#/ask" className="btn border border-paper/40 text-paper">
            🎙️ Try it by voice
          </a>
        </div>
      </div>

      {/* jump to a topic */}
      <nav className="sticky top-0 z-30 -mx-4 mt-6 border-b border-rule bg-paper/95 px-4 py-3 backdrop-blur-sm md:mx-0 md:rounded-lg md:border" aria-label="On this page">
        <div className="flex gap-2 overflow-x-auto pb-1">
          {TOPICS.map(([id, label]) => (
            <a key={id} href={`#/why`} onClick={(e) => { e.preventDefault(); document.getElementById(`why-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" }); }} className="shrink-0 rounded-full border-2 border-rule px-3 py-1.5 text-[14px] font-semibold transition-colors hover:border-haldi hover:bg-haldi/15">
              {label}
            </a>
          ))}
        </div>
      </nav>

      <div className="mt-6 flex flex-col gap-6">
        {T(["fit", "market"], (
          <Sec id="problem" n="1" kicker="The problem" title="Three moments decide a farmer's season, and each one is lost in silence" tags={["fit", "market"]} lit={lit}
            summary={[
              <>Sell: crops sold below MSP because the farmer can't check the price in the moment. In 2025 the all-India mandi average sat ₹1,851 a quintal under MSP for moong and ₹1,910 for groundnut<Src n={13} />.</>,
              "Protect: up to 40% of crops lost to pests and disease, and a guess at the shop means the wrong chemical.",
              <>Recover: localized crop loss must be reported within 72 hours<Src n={14} />, in forms and English calls that shut farmers out.</>,
              "Tap a moment below to hear how a farmer asks, and what Fasal Clinic says back.",
            ]}
            details={<>
              <p><b>Who exactly:</b> small and marginal farmers: 88.44% of India's 16.8 crore holdings, about 14.9 crore, with an average holding of just 0.96 hectare<Src n={[11, 12]} />. They sell small lots, can't hold stock, and one wrong call can wipe out a season's margin.</p>
              <p><b>Sell:</b> Raipur paddy ₹1,999 (CEDA–AGMARKNET) vs MSP ₹2,369<Src n={13} />; ₹7,400 = ₹370 × 20 quintals, an illustration. All-India 2025 mandi averages vs MSP 2025–26: arhar ₹1,133 below, moong ₹1,851 below, groundnut ₹1,910 below<Src n={13} />. A price alone isn't enough: an SMS price service in 100 Maharashtra villages did not raise average prices<Src n={34} />, which is why we give a verdict and a better mandi with its distance.</p>
              <p><b>Protect:</b> up to 40% crop production lost to pests (FAO). One Rajasthan study counted 13–15 spray applications per vegetable cycle<Src n={42} />.</p>
              <p><b>Recover:</b> report localized damage within 72 hours, helpline 14447<Src n={14} />. PMFBY has paid 26.33 crore applications, about ₹2.06 lakh crore<Src n={15} />; 97.34% of ₹1.88 lakh crore in claims had been paid by 30 June 2025<Src n={16} />, yet ₹1,342.03 crore of PMFBY and weather-insurance claims were still pending in Madhya Pradesh alone<Src n={14} />.</p>
              <p><b>Why now:</b> 48.8 crore rural Indians are online (IAMAI–Kantar 2024)<Src n={6} />; 94.4% of rural households have a mobile<Src n={5} />. The phone is already in the village; the help is not in their language.</p>
            </>}>
            <Moments />
          </Sec>
        ))}

        {T(["fit", "voice"], (
          <Sec id="voice" n="2" kicker="Why voice" title="Voice isn't a feature here. It's the only way in." tags={["fit", "voice"]} lit={lit}
            summary={[
              <>Farmers already ask by voice: the Kisan Call Centre answered 54.7 lakh calls in FY21<Src n={7} />, but only from 6 AM to 10 PM<Src n={8} />. WhatsApp is their favourite digital channel (IRRI farmer survey, Odisha)<Src n={44} />.</>,
              <>Voice advice gets used: 90% of Gujarat farmers offered a voice line used it over two years<Src n={1} />; in Odisha two-way voice advice raised rice yields by 1.7%<Src n={[2, 3]} />.</>,
              "Hands are in the soil; typing Kannada or Marathi is slow even for those who can.",
              "So every page opens listening; typing is only the fallback at the bottom.",
            ]}
            details={<>
              <p><b>The evidence, honestly:</b> in Gujarat, 1,200 cotton farmers offered a voice line made 22 calls each on average and were 12.5% more likely to adopt recommended practices, though no yield or profit gain was measured<Src n={1} />. In Odisha, voice advice for 13,675 rice farmers raised yield 1.7% and cut severe loss by 10%<Src n={[2, 3]} />. Voice gets used; the money comes from the decision behind it, so Fasal Clinic is built around decisions.</p>
              <p><b>Who holds the phone:</b> 82.1% of rural households have a smartphone, but only 48.4% of rural women aged 15+ own any mobile, against 80.7% of men<Src n={4} />. So: no sign-up, spoken answers, a shared handset is fine.</p>
              <p><b>Real farm audio is messy:</b> 56.6% of Hindi recordings in one farm-assistant study had more than one speaker<Src n={22} />, so the heard words are shown and the farmer can correct them. Some lower-literacy users don't recognise a microphone icon<Src n={30} />, so voice is invited in words, not hidden behind an icon.</p>
              <p><b>Voice is mainstream:</b> 14 crore Indians use voice commands, 55% of them rural<Src n={6} />.</p>
              <ul>
                <li><b>Opens listening:</b> every tab starts the mic as soon as it shows; no button to find.</li>
                <li><b>Hands-free loop:</b> after each answer the mic opens again; one gentle re-prompt on silence, then it pauses.</li>
                <li><b>Barge-in:</b> talk over a reply to stop it and ask again.</li>
                <li><b>Answers in the language you spoke:</b> detected per question; "तमिल में बोलो" switches every reply after it.</li>
                <li><b>WhatsApp:</b> voice note in, voice note and text back, with an instant "please wait" message.</li>
                <li><b>Crop photo:</b> the one step that isn't voice, because a leaf is easier shown than described. Pictures matter to farmers: in one Punjab KVK survey 47.2% preferred YouTube and 42% WhatsApp<Src n={39} />.</li>
              </ul>
            </>}>
            <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
              {([["54.7 lakh", "Kisan Call Centre calls in FY21", 7], ["90%", "used a voice advice line when offered", 1], ["7", "languages spoken back", 0], ["48.8 cr", "rural Indians online", 6]] as [string, string, number][]).map(([v, l, s]) => (
                <div key={l} className="rounded-lg bg-haldi/15 p-3 text-center">
                  <p className="text-[28px] font-bold">{v}</p>
                  <p className="text-[14px] text-ink-soft">
                    {l}
                    {s > 0 && <Src n={s} />}
                  </p>
                </div>
              ))}
            </div>
          </Sec>
        ))}

        {T(["depth", "tech", "voice"], (
          <Sec id="how" n="3" kicker="How it works" title="Speak → hear back in about 5 seconds" tags={["depth", "tech", "voice"]} lit={lit}
            summary={[
              "Six steps: speak, hear, understand, compute, check, speak back.",
              "The AI only understands the question; every number comes from live data, computed by our code.",
              "Every reply passes number, dose, banned-chemical and crisis checks before it is spoken.",
            ]}
            details={<>
              <p><b>Built by us, beyond the APIs:</b> language rules in 7 languages; intent and slot extraction into a typed form; the mandi fallback chain; MSP and sell-or-wait verdict logic; a fine-tuned ViT leaf model (54 classes, 9 crops); the two-AI agreement gate; number, dose and banned-chemical guards; the crisis script; the 72-hour claim flow; WhatsApp language routing; and the voice-first interface.</p>
              <p><b>Why the checks exist:</b> on a public phone-audio benchmark, a general transcriber missed most Kannada and Telugu words (word error rate 97.5 and 81.2) while an Indic model reached 16.3 and 18.2<Src n={21} />; a leaf model at 99.35% in the lab fell to about 31% on outside photos<Src n={24} />, and fine-tuning on another set lifted cross-dataset accuracy only from 15.08% to 29.73%<Src n={25} />; and 69.3% of market-weeks had no price report in one Assam study<Src n={23} />. So the heard words are shown, a second AI must agree on a leaf, and prices fall back from nearby mandis to the state average, the all-India average, then MSP.</p>
              <p><b>Used as services:</b> gpt-4o-mini-transcribe and Whisper (speech), gpt-4o-mini (understanding, vision second look), gTTS and OpenAI speech (voice), data.gov.in AGMARKNET (prices), Open-Meteo (weather), WhatsApp messaging, Google Cloud Run (hosting).</p>
            </>}>
            <Pipeline />
          </Sec>
        ))}

        {T(["depth", "reliab", "risk", "tech"], (
          <Sec id="fallbacks" n="4" kicker="No single point of failure" title="Break anything. The farmer still gets an answer." tags={["depth", "reliab", "risk", "tech"]} lit={lit}
            summary={[
              "Every part has a backup, and the backup has a backup.",
              "When we don't know, we say \"not sure\" and give a number to call, instead of guessing.",
              "Switch parts off below and watch what takes over.",
            ]}
            details={<>
              <ul>
                <li><b>Leaf disease:</b> our ViT → GPT-4o-mini vision second look → both must agree → otherwise "not sure" + KVK.</li>
                <li><b>Hearing:</b> gpt-4o-mini-transcribe → browser speech → type (Wispr Flow).</li>
                <li><b>Understanding:</b> rules in 7 languages + gpt-4o-mini → rules alone with fixed templates.</li>
                <li><b>Mandi price:</b> live AGMARKNET → nearby mandis → state average → all-India average → MSP + Kisan Call Centre.</li>
                <li><b>Voice reply:</b> gTTS → OpenAI speech → text on screen.</li>
                <li><b>Crisis:</b> never AI: a fixed human-written script + Tele-MANAS 14416.</li>
                <li><b>Hosting:</b> one Cloud Run instance always warm; the Docker image runs anywhere.</li>
              </ul>
              <p><b>What broke and what we fixed:</b> a garden leaf was once called "pepper bacterial spot, 86%". Now a second AI must confirm, so it says "not sure".</p>
            </>}>
            <BreakIt />
          </Sec>
        ))}

        {T(["reliab", "depth"], (
          <Sec id="proof" n="5" kicker="It works today" title="Measured on the live site, not on a slide" tags={["reliab", "depth"]} lit={lit}
            summary={[
              "42 of 42 core farmer questions passed across 7 languages.",
              "279 automated tests and 161 off-script edge cases run on the live site.",
              "A small pilot with 2–3 farmers in Raipur: they asked real questions by voice and were very happy with the results.",
            ]}
            details={<>
              <ul>
                <li><b>Hindi · English · Chhattisgarhi:</b> 18 / 18, median 3.8–4.7 s.</li>
                <li><b>Marathi · Kannada:</b> 12 / 12, median 5.0–5.4 s.</li>
                <li><b>Telugu · Tamil:</b> 12 / 12, median 5.5–6.0 s.</li>
                <li><b>Edge cases:</b> wrong language, mixed language, silence, nonsense, distress, banned chemicals, unknown crops, missing mandi data, very long questions.</li>
              </ul>
              <p><b>Honest limits:</b> the eval questions were typed, so speech recognition comes on top; the leaf model is best on its 9 crops and says "not sure" outside them.</p>
            </>}>
            <Proof />
          </Sec>
        ))}

        {T(["market"], (
          <Sec id="market" n="6" kicker="Market & who pays" title="A 14.9-crore-holding market, paid for by the state" tags={["market"]} lit={lit}
            summary={[
              <>About 14.9 crore small and marginal farm holdings are the core user<Src n={11} />; farmers never pay.</>,
              "The state pays, as a line item next to the Namo Drone Didi programme: we tell each drone what to spray.",
              "Start in one district (Raipur), reach villages through FPOs, KVKs and Drone Didis, and grow by WhatsApp sharing.",
            ]}
            details={<>
              <p><b>What the government gets:</b> fewer wasted sprays and less chemical; a per-village record of which disease is spreading, before it spreads; geo-tagged, time-stamped loss records that speed up PMFBY claims.</p>
              <p><b>Later payers:</b> insurers, per claim filed (cheaper surveys).</p>
              <p><b>Precedents for a state paying:</b> Namo Drone Didi has ₹1,261 crore for 15,000 drones over FY24–26<Src n={27} />; Odisha has tendered for an operator to run its Ama Krushi voice farm-advice service<Src n={43} />; Bharat VISTAAR has ₹150 crore for FY27<Src n={18} />.</p>
              <p><b>Size, as an illustration:</b> ≈₹1,470 crore a year if the state paid ₹99 per small holding a year (14.87 crore × ₹99)<Src n={11} />. At FarmerChat's reported ₹33 per farmer a year<Src n={17} />, the same base is ≈₹490 crore. Planning numbers, not forecasts.</p>
              <p><b>Reach already exists:</b> 56.3 lakh farmers registered in the 10,000-FPO scheme<Src n={28} />, 34,000 certified Krishi Sakhi village trainers<Src n={33} /> and 48.8 crore rural internet users<Src n={6} />.</p>
            </>}>
            <Funnel />
          </Sec>
        ))}

        {T(["market", "risk"], (
          <Sec id="cost" n="7" kicker="Unit economics" title="About ₹0.10 a question. Play with the numbers." tags={["market", "risk"]} lit={lit}
            summary={[
              "Web: about ₹0.10 a question. WhatsApp: about ₹1 a question in total.",
              "About ₹75 a farmer a year at scale, under a ₹99 planning price.",
              "Levers: more rules-only routing, gTTS first for voice, open Indic speech models.",
            ]}
            details={<>
              <p>All costs are planning estimates from current API prices. Open-Meteo is free for non-commercial use and budgeted as paid at scale. gTTS is free with rate limits, with OpenAI speech as the paid backup.</p>
              <p><b>The audio maths:</b> mini transcription is $0.003 a minute and mini speech $0.00025 a second, so 20 seconds in and 30 seconds out is about $0.0085 of audio<Src n={36} />.</p>
              <p><b>For comparison:</b> the Kisan Call Centre cost about ₹72 per call answered in FY21<Src n={29} />; FarmerChat reports ₹33 per farmer a year<Src n={17} />.</p>
            </>}>
            <Calculator />
          </Sec>
        ))}

        {T(["edge"], (
          <Sec id="compete" n="8" kicker="Competitive edge" title="Others do one piece. We do the money moments." tags={["edge"]} lit={lit}
            summary={[
              <>Kisan Call Centre: voice in 22 languages, but 6 AM–10 PM and a queue<Src n={[8, 9]} />. Bharat VISTAAR: voice mandi prices and scheme information<Src n={18} />. Kisan e-Mitra: answers in 11 languages<Src n={10} />. Plantix: photo-first.</>,
              "Voice alone is no longer the edge. Ours is the whole decision in one conversation: a verdict on the trader's offer, a refusal on an uncertain leaf, a 72-hour loss report with the 14447 handoff, and a crisis route. We did not find that whole chain in one competitor's public material.",
              "The moat: grounded numbers, safety gates, village-level outcome data, and a neutral government-paid channel.",
            ]}
            details={<ul>
              <li><b>Grounded numbers:</b> prices, MSP, weather and deadlines are computed from data, never invented by the AI.</li>
              <li><b>Safety gates:</b> dose guardrail, banned-chemical list, fixed crisis script; every reply is checked.</li>
              <li><b>Outcome data:</b> which disease, where, at what price: a village-level record no other app has, and it grows with every question.</li>
              <li><b>Neutral channel:</b> government-paid and never sells inputs, so FPOs and Drone Didis can trust it.</li>
              <li><b>Adoption:</b> no app to install, WhatsApp they already use, in-person introduction through FPOs, KVKs and Drone Didis. Forced installs lose people: nearly 80% of IFFCO Kisan app users churned within two months, against a 1.8 million active voice-SIM base<Src n={32} />. Reminders are opt-in, since farmer callbacks show diminishing returns after 2–3 calls<Src n={31} />.</li>
              <li><b>Others are moving:</b> MahaVISTAAR is adding Marathi, Bhilli and English through BHASHINI<Src n={19} />; KhetiSaathi markets a WhatsApp voice assistant<Src n={20} />; FarmerChat uses expert-reviewed advice<Src n={40} />.</li>
            </ul>}>
            <Matrix />
          </Sec>
        ))}

        {T(["risk"], (
          <Sec id="risks" n="9" kicker="Risks & challenges" title="What could go wrong, and what we already do about it" tags={["risk"]} lit={lit}
            summary={[
              "The big risk is wrong advice, so numbers are computed, doses are capped and unsure answers say so.",
              "Provider outages and price changes are covered by fallbacks and swappable services.",
              "Adoption and payer risk are handled by no-app WhatsApp, neutral advice and a district-first, line-item contract.",
            ]}
            details={<p>Each card shows the risk, how likely or serious it is, and the mitigation already built or on the 30/90-day plan. Nothing here is hidden: the honest limits are in "It works today".</p>}>
            <Risks />
          </Sec>
        ))}

        {T(["market", "edge"], (
          <Sec id="road" n="10" kicker="Roadmap" title="From answering farmers to acting for them" tags={["market", "edge"]} lit={lit}
            summary={[
              "Next 30 days: partner with Namo Drone Didi, KVKs and FPOs; SMS and IVR for feature phones.",
              "Next 90 days: a drone spray plan per field, and claims sent straight to the insurer.",
              "North star: rupees kept per farmer per season.",
            ]}>
            <Roadmap />
          </Sec>
        ))}

        <Sec id="faq" n="11" kicker="Ask us anything" title="Questions people ask us, answered" tags={["depth", "market", "edge", "risk"]} lit={null}
          summary={["Search, or tap a question to open it."]}>
          <Faq />
        </Sec>

        <Sec id="sources" n="12" kicker="Sources" title="Where every figure comes from" tags={["depth", "market"]} lit={null}
          summary={[`${SOURCES.length} public reports, surveys, studies and official releases. Each [S#] tag on this page opens the original.`, "Product figures (languages, timings, tests, costs) are our own measurements and planning estimates."]}
          openLabel="Show all sources" closeLabel="Hide the sources"
          details={
            <ol className="ml-5 list-decimal">
              {SOURCES.map((s, i) => (
                <li key={s.url} id={`why-src-${i + 1}`} className="mt-2 break-words leading-snug">
                  <b>{s.pub}</b>. {s.title}.{" "}
                  <a href={s.url} target="_blank" rel="noreferrer" className="break-all text-green-ink underline underline-offset-2 hover:text-haldi">
                    {s.url}
                  </a>
                </li>
              ))}
            </ol>
          }
        />
      </div>
    </div>
  );
}
