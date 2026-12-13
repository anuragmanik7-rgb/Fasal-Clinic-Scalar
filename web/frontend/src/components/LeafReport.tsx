import { FileDown } from "lucide-react";
import { useRef } from "react";
import type { ResultData } from "@/lib/api";
import { isUncertain } from "@/lib/text";

/** Labels for the printable leaf report, in the 11 languages the app speaks. */
type L = {
  title: string; photo: string; plant: string; issue: string; sure: string; extent: string; now: string; fix: string;
  use: string; avoid: string; prevent: string; harvest: string; feed: string; notes: string; download: string;
  mild: string; moderate: string; severe: string; healthScore: string; unsure: string; none: string; banned: string;
};
const EN: L = {
  title: "Leaf health report", photo: "Leaf photo", plant: "Plant", issue: "Issue found", sure: "How sure", extent: "Extent of damage",
  now: "Immediate actions (today)", fix: "Resolution: what the farmer should do", use: "Pesticides to use (label dose only)",
  avoid: "Pesticides to avoid", prevent: "Prevention for next season", harvest: "Wait before harvest", feed: "Nutrition",
  notes: "Please note", download: "Download report (PDF)", mild: "Mild", moderate: "Moderate", severe: "Severe",
  healthScore: "leaf health", unsure: "Not sure: please send a clearer photo or call your KVK.", none: "None flagged in this advice",
  banned: "Banned or restricted in India: never spray",
};
const LBL: Record<string, Partial<L>> = {
  en: EN,
  hi: { title: "पत्ती स्वास्थ्य रिपोर्ट", photo: "पत्ती की फोटो", plant: "पौधा", issue: "पाई गई समस्या", sure: "कितना पक्का", extent: "नुकसान कितना",
    now: "तुरंत करें (आज ही)", fix: "समाधान: किसान क्या करे", use: "कौन सी दवा डालें (सिर्फ़ लेबल की मात्रा)", avoid: "कौन सी दवा न डालें",
    prevent: "अगले मौसम के लिए बचाव", harvest: "कटाई से पहले रुकें", feed: "पोषण", notes: "ध्यान दें", download: "रिपोर्ट डाउनलोड करें (PDF)",
    mild: "हल्का", moderate: "मध्यम", severe: "गंभीर", healthScore: "पत्ती स्वास्थ्य", unsure: "पक्का नहीं: साफ़ फोटो भेजिए या अपने KVK को फोन कीजिए।",
    none: "इस सलाह में कोई नहीं", banned: "भारत में प्रतिबंधित या सीमित: कभी न छिड़कें" },
  hne: { title: "पत्ता सेहत रिपोर्ट", photo: "पत्ता के फोटो", plant: "पौधा", issue: "मिले समस्या", sure: "कतका पक्का", extent: "नुकसान कतका",
    now: "तुरते करव (आजे)", fix: "समाधान: किसान का करय", use: "कोन दवा डारव (सिरिफ लेबल के मात्रा)", avoid: "कोन दवा झन डारव",
    prevent: "अगला सीजन बर बचाव", harvest: "कटाई ले पहिली रुकव", feed: "पोषण", notes: "धियान देव", download: "रिपोर्ट डाउनलोड करव (PDF)",
    mild: "हल्का", moderate: "मध्यम", severe: "गंभीर", healthScore: "पत्ता सेहत", unsure: "पक्का नइ: साफ फोटो भेजव या अपन KVK ल फोन करव।",
    none: "ए सलाह म कोनो नइ", banned: "भारत म प्रतिबंधित: कभू झन छिड़कव" },
  mr: { title: "पान आरोग्य अहवाल", photo: "पानाचा फोटो", plant: "पीक", issue: "आढळलेली समस्या", sure: "किती खात्री", extent: "नुकसान किती",
    now: "तात्काळ करा (आजच)", fix: "उपाय: शेतकऱ्याने काय करावे", use: "कोणते औषध वापरावे (फक्त लेबलचे प्रमाण)", avoid: "कोणते औषध टाळावे",
    prevent: "पुढील हंगामासाठी प्रतिबंध", harvest: "काढणीपूर्वी थांबा", feed: "पोषण", notes: "लक्षात ठेवा", download: "अहवाल डाउनलोड करा (PDF)",
    mild: "सौम्य", moderate: "मध्यम", severe: "गंभीर", healthScore: "पान आरोग्य", unsure: "खात्री नाही: स्पष्ट फोटो पाठवा किंवा KVK ला फोन करा.",
    none: "या सल्ल्यात काहीही नाही", banned: "भारतात बंदी/मर्यादित: कधीही फवारू नका" },
  bn: { title: "পাতার স্বাস্থ্য রিপোর্ট", photo: "পাতার ছবি", plant: "গাছ", issue: "পাওয়া সমস্যা", sure: "কতটা নিশ্চিত", extent: "ক্ষতির মাত্রা",
    now: "এখনই করুন (আজই)", fix: "সমাধান: কৃষক কী করবেন", use: "কোন ওষুধ দেবেন (শুধু লেবেলের মাত্রা)", avoid: "কোন ওষুধ দেবেন না",
    prevent: "পরের মরসুমের জন্য প্রতিরোধ", harvest: "ফসল তোলার আগে অপেক্ষা", feed: "পুষ্টি", notes: "মনে রাখবেন", download: "রিপোর্ট ডাউনলোড (PDF)",
    mild: "হালকা", moderate: "মাঝারি", severe: "গুরুতর", healthScore: "পাতার স্বাস্থ্য", unsure: "নিশ্চিত নয়: পরিষ্কার ছবি পাঠান বা KVK-তে ফোন করুন।",
    none: "এই পরামর্শে নেই", banned: "ভারতে নিষিদ্ধ বা সীমিত: কখনও স্প্রে করবেন না" },
  or: { title: "ପତ୍ର ସ୍ୱାସ୍ଥ୍ୟ ରିପୋର୍ଟ", photo: "ପତ୍ରର ଫଟୋ", plant: "ଗଛ", issue: "ମିଳିଥିବା ସମସ୍ୟା", sure: "କେତେ ନିଶ୍ଚିତ", extent: "କ୍ଷତି କେତେ",
    now: "ତୁରନ୍ତ କରନ୍ତୁ (ଆଜି)", fix: "ସମାଧାନ: ଚାଷୀ କଣ କରିବେ", use: "କେଉଁ ଔଷଧ ଦେବେ (କେବଳ ଲେବେଲ ମାତ୍ରା)", avoid: "କେଉଁ ଔଷଧ ଦେବେ ନାହିଁ",
    prevent: "ପରବର୍ତ୍ତୀ ଋତୁ ପାଇଁ ପ୍ରତିରୋଧ", harvest: "ଅମଳ ପୂର୍ବରୁ ଅପେକ୍ଷା", feed: "ପୋଷଣ", notes: "ଧ୍ୟାନ ଦିଅନ୍ତୁ", download: "ରିପୋର୍ଟ ଡାଉନଲୋଡ୍ (PDF)",
    mild: "ସାମାନ୍ୟ", moderate: "ମଧ୍ୟମ", severe: "ଗୁରୁତର", healthScore: "ପତ୍ର ସ୍ୱାସ୍ଥ୍ୟ", unsure: "ନିଶ୍ଚିତ ନୁହେଁ: ସ୍ପଷ୍ଟ ଫଟୋ ପଠାନ୍ତୁ କିମ୍ବା KVK କୁ ଫୋନ କରନ୍ତୁ।",
    none: "ଏହି ପରାମର୍ଶରେ ନାହିଁ", banned: "ଭାରତରେ ନିଷିଦ୍ଧ: କେବେ ସ୍ପ୍ରେ କରନ୍ତୁ ନାହିଁ" },
  pa: { title: "ਪੱਤਾ ਸਿਹਤ ਰਿਪੋਰਟ", photo: "ਪੱਤੇ ਦੀ ਫੋਟੋ", plant: "ਪੌਦਾ", issue: "ਮਿਲੀ ਸਮੱਸਿਆ", sure: "ਕਿੰਨਾ ਪੱਕਾ", extent: "ਨੁਕਸਾਨ ਕਿੰਨਾ",
    now: "ਤੁਰੰਤ ਕਰੋ (ਅੱਜ ਹੀ)", fix: "ਹੱਲ: ਕਿਸਾਨ ਕੀ ਕਰੇ", use: "ਕਿਹੜੀ ਦਵਾਈ ਪਾਓ (ਸਿਰਫ਼ ਲੇਬਲ ਮਾਤਰਾ)", avoid: "ਕਿਹੜੀ ਦਵਾਈ ਨਾ ਪਾਓ",
    prevent: "ਅਗਲੇ ਸੀਜ਼ਨ ਲਈ ਬਚਾਅ", harvest: "ਵਾਢੀ ਤੋਂ ਪਹਿਲਾਂ ਰੁਕੋ", feed: "ਪੋਸ਼ਣ", notes: "ਧਿਆਨ ਦਿਓ", download: "ਰਿਪੋਰਟ ਡਾਊਨਲੋਡ (PDF)",
    mild: "ਹਲਕਾ", moderate: "ਦਰਮਿਆਨਾ", severe: "ਗੰਭੀਰ", healthScore: "ਪੱਤਾ ਸਿਹਤ", unsure: "ਪੱਕਾ ਨਹੀਂ: ਸਾਫ਼ ਫੋਟੋ ਭੇਜੋ ਜਾਂ KVK ਨੂੰ ਫੋਨ ਕਰੋ।",
    none: "ਇਸ ਸਲਾਹ ਵਿੱਚ ਕੋਈ ਨਹੀਂ", banned: "ਭਾਰਤ ਵਿੱਚ ਪਾਬੰਦੀਸ਼ੁਦਾ: ਕਦੇ ਨਾ ਛਿੜਕੋ" },
  gu: { title: "પાન આરોગ્ય રિપોર્ટ", photo: "પાનનો ફોટો", plant: "છોડ", issue: "મળેલી સમસ્યા", sure: "કેટલું નક્કી", extent: "નુકસાન કેટલું",
    now: "તરત કરો (આજે જ)", fix: "ઉપાય: ખેડૂતે શું કરવું", use: "કઈ દવા વાપરવી (ફક્ત લેબલ માત્રા)", avoid: "કઈ દવા ટાળવી",
    prevent: "આવતી સીઝન માટે બચાવ", harvest: "કાપણી પહેલાં રાહ જુઓ", feed: "પોષણ", notes: "ધ્યાન આપો", download: "રિપોર્ટ ડાઉનલોડ (PDF)",
    mild: "હળવું", moderate: "મધ્યમ", severe: "ગંભીર", healthScore: "પાન આરોગ્ય", unsure: "નક્કી નથી: સ્પષ્ટ ફોટો મોકલો અથવા KVK ને ફોન કરો.",
    none: "આ સલાહમાં કોઈ નથી", banned: "ભારતમાં પ્રતિબંધિત: ક્યારેય છાંટશો નહીં" },
  kn: { title: "ಎಲೆ ಆರೋಗ್ಯ ವರದಿ", photo: "ಎಲೆಯ ಫೋಟೋ", plant: "ಸಸ್ಯ", issue: "ಕಂಡ ಸಮಸ್ಯೆ", sure: "ಎಷ್ಟು ಖಚಿತ", extent: "ಹಾನಿಯ ಪ್ರಮಾಣ",
    now: "ತಕ್ಷಣ ಮಾಡಿ (ಇಂದೇ)", fix: "ಪರಿಹಾರ: ರೈತ ಏನು ಮಾಡಬೇಕು", use: "ಯಾವ ಔಷಧ ಬಳಸಬೇಕು (ಲೇಬಲ್ ಪ್ರಮಾಣ ಮಾತ್ರ)", avoid: "ಯಾವ ಔಷಧ ಬಳಸಬಾರದು",
    prevent: "ಮುಂದಿನ ಹಂಗಾಮಿಗೆ ತಡೆ", harvest: "ಕೊಯ್ಲಿಗೆ ಮೊದಲು ಕಾಯಿರಿ", feed: "ಪೋಷಣೆ", notes: "ಗಮನಿಸಿ", download: "ವರದಿ ಡೌನ್‌ಲೋಡ್ (PDF)",
    mild: "ಸೌಮ್ಯ", moderate: "ಮಧ್ಯಮ", severe: "ತೀವ್ರ", healthScore: "ಎಲೆ ಆರೋಗ್ಯ", unsure: "ಖಚಿತವಿಲ್ಲ: ಸ್ಪಷ್ಟ ಫೋಟೋ ಕಳುಹಿಸಿ ಅಥವಾ KVK ಗೆ ಕರೆ ಮಾಡಿ.",
    none: "ಈ ಸಲಹೆಯಲ್ಲಿ ಇಲ್ಲ", banned: "ಭಾರತದಲ್ಲಿ ನಿಷೇಧಿತ: ಎಂದಿಗೂ ಸಿಂಪಡಿಸಬೇಡಿ" },
  te: { title: "ఆకు ఆరోగ్య నివేదిక", photo: "ఆకు ఫోటో", plant: "మొక్క", issue: "కనిపించిన సమస్య", sure: "ఎంత ఖచ్చితం", extent: "నష్టం ఎంత",
    now: "వెంటనే చేయండి (ఈ రోజే)", fix: "పరిష్కారం: రైతు ఏమి చేయాలి", use: "ఏ మందు వాడాలి (లేబుల్ మోతాదు మాత్రమే)", avoid: "ఏ మందు వాడకూడదు",
    prevent: "వచ్చే సీజన్‌కు నివారణ", harvest: "కోతకు ముందు ఆగండి", feed: "పోషణ", notes: "గమనించండి", download: "నివేదిక డౌన్‌లోడ్ (PDF)",
    mild: "తక్కువ", moderate: "మధ్యస్థం", severe: "తీవ్రం", healthScore: "ఆకు ఆరోగ్యం", unsure: "ఖచ్చితం కాదు: స్పష్టమైన ఫోటో పంపండి లేదా KVK కి కాల్ చేయండి.",
    none: "ఈ సలహాలో ఏదీ లేదు", banned: "భారతదేశంలో నిషేధితం: ఎప్పుడూ పిచికారీ చేయవద్దు" },
  ta: { title: "இலை ஆரோக்கிய அறிக்கை", photo: "இலையின் புகைப்படம்", plant: "செடி", issue: "கண்ட பிரச்சனை", sure: "எவ்வளவு உறுதி", extent: "சேதத்தின் அளவு",
    now: "உடனே செய்யுங்கள் (இன்றே)", fix: "தீர்வு: விவசாயி என்ன செய்ய வேண்டும்", use: "எந்த மருந்து பயன்படுத்தலாம் (லேபிள் அளவு மட்டும்)", avoid: "எந்த மருந்து தவிர்க்க வேண்டும்",
    prevent: "அடுத்த பருவத்திற்கான தடுப்பு", harvest: "அறுவடைக்கு முன் காத்திருங்கள்", feed: "ஊட்டச்சத்து", notes: "கவனிக்கவும்", download: "அறிக்கை பதிவிறக்கம் (PDF)",
    mild: "லேசானது", moderate: "நடுத்தரம்", severe: "கடுமையானது", healthScore: "இலை ஆரோக்கியம்", unsure: "உறுதியில்லை: தெளிவான புகைப்படம் அனுப்புங்கள் அல்லது KVK-ஐ அழையுங்கள்.",
    none: "இந்த ஆலோசனையில் இல்லை", banned: "இந்தியாவில் தடைசெய்யப்பட்டது: ஒருபோதும் தெளிக்காதீர்கள்" },
};
export const reportLabels = (lang: string): L => ({ ...EN, ...(LBL[lang] || {}) });

/** Chemicals our advice must never name (banned in India); the reply guard checks the full list. */
const ALWAYS_AVOID = ["Endosulfan", "Monocrotophos", "Methyl Parathion", "Phorate"];

type Parts = { issue: string[]; now: string[]; use: string[]; feed: string[]; prevent: string[]; harvest: string[]; other: string[] };
const MARKS: [keyof Parts, string][] = [["issue", "🌿"], ["now", "⚡"], ["use", "💊"], ["feed", "🧪"], ["prevent", "🛡"], ["harvest", "⏰"]];

/** Splits the advice text into its parts by the markers the advice writer puts on each section. */
export function splitAdvice(text: string | null | undefined, recs: string[] | null | undefined): Parts {
  const p: Parts = { issue: [], now: [], use: [], feed: [], prevent: [], harvest: [], other: [] };
  let cur: keyof Parts = "other";
  const lines = (text || "").split(/\n+/).map((l) => l.trim()).filter(Boolean);
  for (const raw of lines) {
    const hit = MARKS.find(([, m]) => raw.includes(m));
    if (hit) cur = hit[0];
    const clean = raw
      .replace(/^\d+\.\s*/, "")
      .replace(/[🌿⚡💊🧪🛡️⏰️]/gu, "")
      .replace(/\*\*/g, "")
      .replace(/^[-•]\s*/, "")
      .trim();
    if (!clean) continue;
    // Drop a bare heading such as "Exact treatment:"; keep the sentence after a "Heading:" prefix
    const afterColon = hit && /^[^.:]{2,60}:\s*(.+)$/.exec(clean);
    if (hit && /^[^.]{2,60}:$/.test(clean)) continue;
    if (hit && clean.length < 48 && !/[.।|]$/.test(clean) && !afterColon) continue; // a heading line such as "What disease is this?"
    p[cur].push(afterColon ? afterColon[1] : clean);
  }
  const marketish = /mandi|market|sell|price|मंडी|भाव|बाज़ार|बेच|बाजार/i;
  for (const r of recs || []) if (r && !marketish.test(r) && !p.other.includes(r)) p.other.push(r);
  return p;
}

function extentOf(r: ResultData, l: L): { word: string; score: number | null } {
  const sev = (r.severity || "").toLowerCase();
  const score = r.health?.before ?? null;
  let word = sev.includes("sev") || sev.includes("high") ? l.severe : sev.includes("mod") || sev.includes("med") ? l.moderate : sev.includes("mild") || sev.includes("low") ? l.mild : "";
  if (!word && score != null) word = score < 40 ? l.severe : score < 70 ? l.moderate : l.mild;
  return { word, score };
}

const cssText = `
.lr{font-family:'Noto Sans','Nirmala UI','Segoe UI',system-ui,sans-serif;color:#13202f;background:#fff;max-width:760px;margin:0 auto;padding:28px 30px;border:1px solid #d9dee6;border-radius:14px;line-height:1.45}
.lr h1{font-size:24px;margin:0;color:#0b4d33}.lr .sub{color:#4b5768;font-size:13px;margin-top:2px}
.lr .top{display:flex;gap:18px;margin-top:16px;flex-wrap:wrap}.lr .top img{width:240px;max-width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:10px;border:1px solid #d9dee6}
.lr dl{flex:1;min-width:220px;margin:0;display:grid;grid-template-columns:auto 1fr;gap:6px 14px;align-content:start}.lr dt{color:#4b5768;font-size:13px}.lr dd{margin:0;font-weight:600}
.lr .bar{height:8px;border-radius:6px;background:#e8ecf1;overflow:hidden;margin-top:4px}.lr .bar i{display:block;height:100%;background:#d97706}
.lr h2{font-size:15px;margin:18px 0 6px;padding-bottom:4px;border-bottom:2px solid #f0b429;color:#0b4d33}
.lr ul{margin:0;padding-left:20px}.lr li{margin:3px 0}.lr .avoid li{color:#a61b1b}.lr .use li{color:#0f6b3a}
.lr .warn{background:#fff7e6;border:1px solid #f0b429;border-radius:8px;padding:8px 10px;margin-top:12px}
.lr .foot{margin-top:16px;font-size:12px;color:#4b5768;border-top:1px solid #d9dee6;padding-top:8px}
@media print{.lr{border:0;padding:0}}`;

interface Props {
  result: ResultData;
  image?: string | null;
  at?: Date;
  place?: string;
}

/** A printable one-page leaf report: photo, plant, issue, extent, what to do today, what to spray and what never to spray. */
export function LeafReport({ result: r, image, at = new Date(), place }: Props) {
  const lang = r.lang || "en";
  const l = reportLabels(lang);
  const ref = useRef<HTMLDivElement>(null);
  const uncertain = isUncertain(r);
  const d = r.diagnosis;
  const parts = splitAdvice(r.treatment, r.recommendations);
  const ext = extentOf(r, l);
  const avoid = [
    ...(r.compliance?.violations || []).map((v) => (typeof v === "string" ? v : v.name)),
    ...ALWAYS_AVOID,
  ].filter((v, i, a) => v && a.indexOf(v) === i);
  const stamp = new Intl.DateTimeFormat(`${lang === "hne" ? "hi" : lang}-IN`, { dateStyle: "medium", timeStyle: "short" }).format(at);
  // Resolution: the full treatment; "to use" lists only the lines that name a dose
  const flagged = (x: string) => (r.compliance?.violations || []).some((v) => x.toLowerCase().includes((typeof v === "string" ? v : v.name).toLowerCase()));
  const fix = [...parts.use, ...parts.other].filter((x) => !flagged(x));
  const firstSentence = (x: string) => (x.split(/(?<=[.।])\s/)[0] || x).trim();
  // Names only: a line with no dose in it, or the first sentence of a line before its dose
  const useList = parts.use
    .filter((x) => !/:$/.test(x))
    .map((x) => (/\d/.test(x) ? firstSentence(x) : x))
    .filter((x) => !/\d/.test(x))
    .map((x) => x.replace(/^[^:]{1,14}:\s*/, ""))
    .filter((x, i, a) => x && a.indexOf(x) === i)
    .filter((x) => !avoid.some((v) => x.toLowerCase().includes(v.toLowerCase()))); // never list a flagged chemical as safe

  const download = () => {
    const html = ref.current?.outerHTML;
    if (!html) return;
    const w = window.open("", "_blank");
    if (!w) return;
    w.document.write(
      `<!DOCTYPE html><html lang="${lang}"><head><meta charset="utf-8"><title>${l.title} · Fasal Clinic</title><style>@page{size:A4;margin:12mm}body{margin:0}${cssText}</style></head><body>${html}<script>setTimeout(()=>print(),400)<\/script></body></html>`,
    );
    w.document.close();
  };

  const List = ({ items, cls }: { items: string[]; cls?: string }) => (
    <ul className={cls}>
      {items.map((s, i) => (
        <li key={i}>{s}</li>
      ))}
    </ul>
  );

  return (
    <div>
      <style>{cssText}</style>
      <div ref={ref} className="lr" lang={lang}>
        <h1>🌾 Fasal Clinic · {l.title}</h1>
        <div className="sub">
          {stamp}
          {place ? ` · ${place}` : ""}
        </div>
        <div className="top">
          {image && <img src={image} alt={l.photo} />}
          <dl>
            <dt>{l.plant}</dt>
            <dd>{r.crop ? r.crop.charAt(0).toUpperCase() + r.crop.slice(1) : "—"}</dd>
            <dt>{l.issue}</dt>
            <dd>{uncertain || !d ? l.unsure : d.name}</dd>
            {d && d.confidence > 0 && (
              <>
                <dt>{l.sure}</dt>
                <dd>{Math.round(d.confidence * 100)}%</dd>
              </>
            )}
            {ext.word && (
              <>
                <dt>{l.extent}</dt>
                <dd>
                  {ext.word}
                  {ext.score != null && (
                    <span style={{ fontWeight: 400, color: "#4b5768" }}>
                      {" "}
                      · {l.healthScore} {Math.round(ext.score)}/100
                    </span>
                  )}
                  {ext.score != null && (
                    <div className="bar">
                      <i style={{ width: `${100 - ext.score}%` }} />
                    </div>
                  )}
                </dd>
              </>
            )}
            {r.yield_loss && (
              <>
                <dt>—</dt>
                <dd>{r.yield_loss}</dd>
              </>
            )}
          </dl>
        </div>

        {parts.issue.length > 0 && (
          <>
            <h2>{l.issue}</h2>
            <List items={parts.issue} />
          </>
        )}
        {parts.now.length > 0 && (
          <>
            <h2>{l.now}</h2>
            <List items={parts.now} />
          </>
        )}
        {fix.length > 0 && (
          <>
            <h2>{l.fix}</h2>
            <List items={fix} />
          </>
        )}
        <h2>{l.use}</h2>
        {useList.length > 0 ? <List items={useList} cls="use" /> : <p>{l.none}</p>}
        <h2>{l.avoid}</h2>
        <ul className="avoid">
          {avoid.map((a) => (
            <li key={a}>
              <b>{a}</b> · {l.banned}
            </li>
          ))}
        </ul>
        {parts.feed.length > 0 && (
          <>
            <h2>{l.feed}</h2>
            <List items={parts.feed} />
          </>
        )}
        {parts.prevent.length > 0 && (
          <>
            <h2>{l.prevent}</h2>
            <List items={parts.prevent} />
          </>
        )}
        {parts.harvest.length > 0 && (
          <>
            <h2>{l.harvest}</h2>
            <List items={parts.harvest} />
          </>
        )}
        {(r.compliance?.disclaimers?.length ?? 0) > 0 && (
          <div className="warn">
            <b>{l.notes}:</b> {r.compliance!.disclaimers!.join(" · ")}
          </div>
        )}
        <div className="foot">Fasal Clinic · Kisan Call Centre 1800-180-1551 · Tele-MANAS 14416</div>
      </div>
      <button type="button" className="btn btn-line mt-3" onClick={download}>
        <FileDown className="size-5" aria-hidden="true" />
        <span>{l.download}</span>
      </button>
    </div>
  );
}

export const leafReportLabels = reportLabels;
