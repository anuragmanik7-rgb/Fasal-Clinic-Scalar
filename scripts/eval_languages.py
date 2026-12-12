"""Per-language eval: 6 core farmer questions x 7 languages against a running server.

    python scripts/eval_languages.py http://127.0.0.1:8010 > docs/EVAL.md

Pass = the right intent, a reply in the language's own script, and spoken audio.
"""
from __future__ import annotations

import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8010"
KINDS = ["price", "rain", "water", "disease", "hail claim", "trader offer"]
EXPECT = ["market", "weather", "water", "diagnose", "loss", "market"]
PLACE = {"en": ("Chhattisgarh", "Raipur"), "hi": ("Chhattisgarh", "Raipur"), "hne": ("Chhattisgarh", "Raipur"),
         "mr": ("Maharashtra", "Nagpur"), "kn": ("Karnataka", "Mysuru"), "te": ("Telangana", "Warangal"),
         "ta": ("Tamil Nadu", "Thanjavur")}
SCRIPT = {"en": r"[A-Za-z]", "hi": r"[ऀ-ॿ]", "hne": r"[ऀ-ॿ]", "mr": r"[ऀ-ॿ]",
          "kn": r"[ಀ-೿]", "te": r"[ఀ-౿]", "ta": r"[஀-௿]"}
NAMES = {"en": "English", "hi": "Hindi", "hne": "Chhattisgarhi", "mr": "Marathi", "kn": "Kannada",
         "te": "Telugu", "ta": "Tamil"}
Q = {
    "en": ["What is the price of paddy?", "Will it rain tomorrow?", "When should I water my wheat?",
           "My tomato leaves have yellow spots", "Hail damaged my crop, how do I claim insurance?",
           "A trader is offering 1900 for my paddy, is it fair?"],
    "hi": ["धान का भाव क्या है?", "कल बारिश होगी क्या?", "गेहूं में पानी कब दूं?", "टमाटर के पत्तों पर पीले धब्बे हैं",
           "ओले से फसल खराब हो गई, बीमा कैसे मिलेगा?", "व्यापारी धान का 1900 दे रहा है, ठीक है?"],
    "hne": ["धान के भाव का हे?", "काली पानी गिरही का?", "गहूं म पानी कब देवंव?", "टमाटर के पत्ता म पिंयर दाग हे",
            "ओला गिरे ले फसल खराब होगे, बीमा कइसे मिलही?", "बेपारी धान के 1900 देत हे, ठीक हे का?"],
    "mr": ["भाताचा भाव काय आहे?", "उद्या पाऊस पडेल का?", "गव्हाला पाणी कधी द्यावे?", "टोमॅटोच्या पानांवर पिवळे डाग आहेत",
           "गारपिटीने पीक खराब झाले, विमा कसा मिळेल?", "व्यापारी भाताला 1900 देत आहे, योग्य आहे का?"],
    "kn": ["ಭತ್ತದ ಬೆಲೆ ಎಷ್ಟು?", "ನಾಳೆ ಮಳೆ ಬರುತ್ತದೆಯೇ?", "ಗೋಧಿಗೆ ಯಾವಾಗ ನೀರು ಕೊಡಬೇಕು?", "ಟೊಮೆಟೊ ಎಲೆಗಳ ಮೇಲೆ ಹಳದಿ ಕಲೆಗಳಿವೆ",
           "ಆಲಿಕಲ್ಲು ಮಳೆಯಿಂದ ಬೆಳೆ ಹಾಳಾಯಿತು, ವಿಮೆ ಹೇಗೆ ಸಿಗುತ್ತದೆ?", "ವ್ಯಾಪಾರಿ ಭತ್ತಕ್ಕೆ 1900 ಕೊಡುತ್ತಿದ್ದಾನೆ, ಸರಿಯೇ?"],
    "te": ["వరి ధర ఎంత?", "రేపు వర్షం పడుతుందా?", "గోధుమకు ఎప్పుడు నీళ్లు పెట్టాలి?", "టమాటా ఆకులపై పసుపు మచ్చలు ఉన్నాయి",
           "వడగళ్ల వానతో పంట పాడైంది, బీమా ఎలా వస్తుంది?", "వ్యాపారి వరికి 1900 ఇస్తున్నాడు, సరైనదేనా?"],
    "ta": ["நெல் விலை என்ன?", "நாளை மழை பெய்யுமா?", "கோதுமைக்கு எப்போது தண்ணீர் விட வேண்டும்?",
           "தக்காளி இலைகளில் மஞ்சள் புள்ளிகள் உள்ளன", "ஆலங்கட்டி மழையால் பயிர் சேதமானது, காப்பீடு எப்படி கிடைக்கும்?",
           "வியாபாரி நெல்லுக்கு 1900 தருகிறார், சரியா?"],
}


def run(job):
    lang, i, text = job
    st, di = PLACE[lang]
    t0 = time.time()
    try:
        r = requests.post(f"{BASE}/api/voice", json={"text": text, "lang": lang, "state": st, "district": di},
                          timeout=90).json()
    except Exception as e:  # noqa: BLE001
        return lang, i, False, f"error {type(e).__name__}", time.time() - t0, ""
    secs = time.time() - t0
    reply = r.get("reply") or ""
    problems = []
    if r.get("intent") != EXPECT[i]:
        problems.append(f"intent {r.get('intent')}")
    if lang != "en" and len(re.findall(SCRIPT[lang], reply)) < 10:
        problems.append("wrong script")
    if not r.get("audio"):
        problems.append("no audio")
    if i == 5 and not ((r.get("card") or {}).get("data") or {}).get("offer"):
        problems.append("no offer verdict")
    return lang, i, not problems, ", ".join(problems), secs, reply


jobs = [(lang, i, t) for lang, qs in Q.items() for i, t in enumerate(qs)]
with ThreadPoolExecutor(4) as ex:
    results = list(ex.map(run, jobs))

print("# Per-language eval\n")
print(f"{len(jobs)} questions: 6 core farmer questions in each of 7 languages, typed (not spoken) against "
      f"`/api/voice`. Pass = right intent, reply in the language's own script, and spoken audio. "
      f"Run on {time.strftime('%d %b %Y %H:%M')}.\n")
print("| Language | " + " | ".join(KINDS) + " | Pass | Median time |")
print("|---|" + "---|" * (len(KINDS) + 2))
fails = []
for lang in Q:
    rows = sorted([r for r in results if r[0] == lang], key=lambda r: r[1])
    cells = ["✅" if r[2] else "❌" for r in rows]
    times = sorted(r[4] for r in rows)
    print(f"| {NAMES[lang]} | " + " | ".join(cells) + f" | {sum(r[2] for r in rows)}/6 | {times[len(times)//2]:.1f} s |")
    fails += [(NAMES[lang], KINDS[r[1]], r[3], r[5][:120]) for r in rows if not r[2]]
total = sum(r[2] for r in results)
print(f"\n**Total: {total}/{len(jobs)} ({round(100 * total / len(jobs))}%).**\n")
if fails:
    print("## What failed\n")
    for name, kind, why, reply in fails:
        print(f"- {name}, {kind}: {why}. Reply: \"{reply}\"")
