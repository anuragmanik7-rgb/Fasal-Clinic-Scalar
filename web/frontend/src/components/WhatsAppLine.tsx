import { MessageCircle } from "lucide-react";
import { useUi } from "@/lib/ui";
import { cn } from "@/lib/utils";

/** The WhatsApp number (Twilio sandbox) and the join words the farmer sends first. */
export const WA_NUMBER = "+1 415 523 8886";
export const WA_JOIN = "join bright-blanket";
export const WA_LINK = `https://wa.me/14155238886?text=${encodeURIComponent(WA_JOIN)}`;

const LINE: Record<string, [string, string]> = {
  en: ["Now live on WhatsApp too", "Send “{join}” to {num}, then send “hi”. Ask by voice note or send a leaf photo."],
  hi: ["अब WhatsApp पर भी चालू", "{num} पर “{join}” भेजिए, फिर “hi” भेजिए। वॉइस नोट में पूछिए या पत्ती की फोटो भेजिए।"],
  hne: ["अब WhatsApp म घलो चालू", "{num} म “{join}” भेजव, फेर “hi” भेजव। वॉइस नोट म पूछव या पत्ता के फोटो भेजव।"],
  mr: ["आता WhatsApp वरही सुरू", "{num} वर “{join}” पाठवा, मग “hi” पाठवा. व्हॉइस नोटमध्ये विचारा किंवा पानाचा फोटो पाठवा."],
  bn: ["এখন WhatsApp-এও চালু", "{num} নম্বরে “{join}” পাঠান, তারপর “hi” পাঠান। ভয়েস নোটে জিজ্ঞেস করুন বা পাতার ছবি পাঠান।"],
  or: ["ଏବେ WhatsApp ରେ ମଧ୍ୟ ଚାଲୁ", "{num} କୁ “{join}” ପଠାନ୍ତୁ, ତାପରେ “hi” ପଠାନ୍ତୁ। ଭଏସ୍ ନୋଟରେ ପଚାରନ୍ତୁ କିମ୍ବା ପତ୍ରର ଫଟୋ ପଠାନ୍ତୁ।"],
  pa: ["ਹੁਣ WhatsApp ’ਤੇ ਵੀ ਚਾਲੂ", "{num} ’ਤੇ “{join}” ਭੇਜੋ, ਫਿਰ “hi” ਭੇਜੋ। ਵੌਇਸ ਨੋਟ ਵਿੱਚ ਪੁੱਛੋ ਜਾਂ ਪੱਤੇ ਦੀ ਫੋਟੋ ਭੇਜੋ।"],
  gu: ["હવે WhatsApp પર પણ ચાલુ", "{num} પર “{join}” મોકલો, પછી “hi” મોકલો. વૉઇસ નોટમાં પૂછો અથવા પાનનો ફોટો મોકલો."],
  kn: ["ಈಗ WhatsApp ನಲ್ಲೂ ಲಭ್ಯ", "{num} ಗೆ “{join}” ಕಳುಹಿಸಿ, ನಂತರ “hi” ಕಳುಹಿಸಿ. ವಾಯ್ಸ್ ನೋಟ್‌ನಲ್ಲಿ ಕೇಳಿ ಅಥವಾ ಎಲೆಯ ಫೋಟೋ ಕಳುಹಿಸಿ."],
  te: ["ఇప్పుడు WhatsApp లో కూడా అందుబాటులో", "{num} కి “{join}” పంపండి, తర్వాత “hi” పంపండి. వాయిస్ నోట్‌లో అడగండి లేదా ఆకు ఫోటో పంపండి."],
  ta: ["இப்போது WhatsApp-லும் கிடைக்கிறது", "{num} எண்ணுக்கு “{join}” அனுப்புங்கள், பிறகு “hi” அனுப்புங்கள். குரல் செய்தியில் கேளுங்கள் அல்லது இலையின் புகைப்படம் அனுப்புங்கள்."],
};

export function WhatsAppLine({ className }: { className?: string }) {
  const { lang } = useUi();
  const [title, body] = LINE[lang] || LINE.en;
  return (
    <a
      href={WA_LINK}
      target="_blank"
      rel="noreferrer"
      className={cn("flex items-start gap-3 rounded-xl border border-green-ink/40 bg-green-ink/5 px-4 py-3 text-left no-underline hover:bg-green-ink/10", className)}
    >
      <MessageCircle className="mt-0.5 size-6 shrink-0 text-green-ink" aria-hidden="true" />
      <span className="leading-snug">
        <span className="block font-semibold text-green-ink">{title}</span>
        <span className="block text-[15px] text-ink">{body.replace("{join}", WA_JOIN).replace("{num}", WA_NUMBER)}</span>
      </span>
    </a>
  );
}
