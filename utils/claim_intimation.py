"""A pre-filled PMFBY crop-loss intimation: the message a farmer reads out on 14447 or sends
to the insurer, bank or agriculture officer within 72 hours.

Everything the app knows is filled in (crop, season, cause and date, district and GPS, record
number); what only the farmer knows (name, mobile, village/khasra, account or policy number,
area) is left as a blank line to fill. Templates in en/hi/mr/hne; the insurer copy is always
in English. Never raises: a broken intimation must not break a loss reply.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))
BLANK = "________"
HELPLINE = "14447"

CAUSE = {
    "en": {"hail": "Hailstorm", "heavy_rain": "Very heavy rain / flooding", "strong_wind": "Strong wind",
           "thunderstorm": "Thunderstorm", "disease": "Crop disease", "pest": "Pest attack",
           "weather": "Bad weather", "unknown": "Crop damage"},
    "hi": {"hail": "ओलावृष्टि", "heavy_rain": "भारी बारिश / जलभराव", "strong_wind": "तेज़ आंधी",
           "thunderstorm": "आंधी-तूफान", "disease": "फसल रोग", "pest": "कीट प्रकोप",
           "weather": "खराब मौसम", "unknown": "फसल नुकसान"},
    "mr": {"hail": "गारपीट", "heavy_rain": "अतिवृष्टी / पूर", "strong_wind": "जोरदार वारा",
           "thunderstorm": "वादळ", "disease": "पीक रोग", "pest": "कीड प्रादुर्भाव",
           "weather": "खराब हवामान", "unknown": "पीक नुकसान"},
    "hne": {"hail": "ओला", "heavy_rain": "भारी पानी / पूरा", "strong_wind": "तेज़ आंधी",
            "thunderstorm": "आंधी-तूफान", "disease": "फसल रोग", "pest": "कीरा",
            "weather": "खराब मौसम", "unknown": "फसल नुकसान"},
}
SEASON = {
    "en": {"kharif": "Kharif", "rabi": "Rabi", "zaid": "Zaid"},
    "hi": {"kharif": "खरीफ", "rabi": "रबी", "zaid": "जायद"},
    "mr": {"kharif": "खरीप", "rabi": "रब्बी", "zaid": "उन्हाळी"},
    "hne": {"kharif": "खरीफ", "rabi": "रबी", "zaid": "जायद"},
}
LABELS = {
    "en": ["PMFBY crop loss intimation", "Farmer name", "Mobile", "Village / khasra (survey) no.",
           "Bank account or policy no.", "Crop", "Area affected (acre)", "Cause of loss", "Location",
           "Fasal Clinic record", "Reported on"],
    "hi": ["PMFBY फसल नुकसान सूचना", "किसान का नाम", "मोबाइल", "गाँव / खसरा नंबर",
           "बैंक खाता या पॉलिसी नंबर", "फसल", "नुकसान वाला रकबा (एकड़)", "नुकसान का कारण", "जगह",
           "फसल क्लिनिक रिकॉर्ड", "सूचना की तारीख"],
    "mr": ["PMFBY पीक नुकसान सूचना", "शेतकऱ्याचे नाव", "मोबाईल", "गाव / गट (सर्वे) क्रमांक",
           "बँक खाते किंवा पॉलिसी क्रमांक", "पीक", "बाधित क्षेत्र (एकर)", "नुकसानाचे कारण", "ठिकाण",
           "फसल क्लिनिक नोंद", "सूचनेची तारीख"],
    "hne": ["PMFBY फसल नुकसान सूचना", "किसान के नाम", "मोबाइल", "गाँव / खसरा नंबर",
            "बैंक खाता या पॉलिसी नंबर", "फसल", "नुकसान वाला रकबा (एकड़)", "नुकसान के कारन", "जगह",
            "फसल क्लिनिक रिकॉर्ड", "सूचना के तारीख"],
}
ON = {"en": "on", "hi": "को", "mr": "रोजी", "hne": "के"}


KHARIF_CROPS = {"rice", "paddy", "cotton", "soybean", "maize", "groundnut", "ragi"}
ALIASES = {"paddy": "rice", "corn": "maize", "soya": "soybean"}


_SAID = [  # what the farmer said happened, when the weather data saw nothing
    ("hail", ("hail", "ओल", "ola ", "olavrishti", "गारपी", "ಆಲಿಕಲ್ಲು", "వడగళ్ల", "ஆலங்கட்டி")),
    ("heavy_rain", ("flood", "heavy rain", "बाढ़", "भारी बारिश", "पूर", "अतिवृष्टी", "जलभराव", "ಪ್ರವಾಹ", "వరద", "வெள்ள")),
    ("strong_wind", ("wind", "storm", "आंधी", "तूफ़ान", "तूफान", "वादळ", "ಬಿರುಗಾಳಿ", "గాలి", "புயல்")),
    ("pest", ("pest", "insect", "कीट", "कीड़", "कीड", "ಕೀಟ", "పురుగు", "பூச்சி")),
    ("disease", ("disease", "रोग", "बीमारी", "ರೋಗ", "తెగులు", "நோய்")),
]


def cause_from_words(text: str | None) -> str | None:
    t = (text or "").lower()
    for cause, words in _SAID:
        if any(w in t for w in words):
            return cause
    return None


def _season(when: date, crop: str | None = None) -> str:
    m = when.month
    if crop in KHARIF_CROPS and m in (11, 12):  # a standing kharif crop hit before the late harvest
        return "kharif"
    return "kharif" if 6 <= m <= 10 else "zaid" if m in (4, 5) else "rabi"


def _season_year(season: str, when: date) -> str:
    if season == "rabi":  # rabi spans the new year: Nov 2026-Mar 2027 is "Rabi 2026-27"
        start = when.year if when.month >= 11 else when.year - 1
        return f"{start}-{str(start + 1)[2:]}"
    return str(when.year)


def _when(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value.astimezone(IST)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=IST)
    if isinstance(value, str) and value:
        try:
            d = datetime.fromisoformat(value)
            return (d if d.tzinfo else d.replace(tzinfo=IST)).astimezone(IST)
        except ValueError:
            return None
    return None


def _text(lang: str, *, crop: str | None, season: str, season_year: str, cause: str, loss_day: str | None,
          place: str, coords: str | None, record_id: str | None, reported: str) -> str:
    L = LABELS[lang]
    cause_w = CAUSE[lang].get(cause) or CAUSE[lang]["unknown"]
    if loss_day:
        cause_w = f"{cause_w} {ON[lang]} {loss_day}" if lang == "en" else f"{cause_w}, {loss_day} {ON[lang]}"
    crop_w = f"{crop} ({SEASON[lang].get(season, season)} {season_year})" if crop else \
        f"{BLANK} ({SEASON[lang].get(season, season)} {season_year})"
    where = place + (f" ({coords})" if coords else "")
    lines = [
        L[0],
        f"{L[1]}: {BLANK}",
        f"{L[2]}: {BLANK}",
        f"{L[3]}: {BLANK}",
        f"{L[4]}: {BLANK}",
        f"{L[5]}: {crop_w}",
        f"{L[6]}: {BLANK}",
        f"{L[7]}: {cause_w}",
        f"{L[8]}: {where}",
    ]
    if record_id:
        lines.append(f"{L[9]}: {record_id}")
    lines.append(f"{L[10]}: {reported}")
    return "\n".join(lines)


def build(*, lang: str = "en", crop: str | None = None, cause: str | None = None, loss_at: Any = None,
          state: str | None = None, district: str | None = None, lat: float | None = None,
          lon: float | None = None, record_id: str | None = None, now: datetime | None = None
          ) -> dict[str, Any] | None:
    """{"text": in the farmer's language (en/hi/mr/hne, else English), "text_en": the insurer copy,
    "lang", "helpline", "blanks": what the farmer still has to fill}."""
    try:
        now = (now or datetime.now(IST)).astimezone(IST)
        crop = ALIASES.get(str(crop or "").lower().strip(), str(crop or "").lower().strip()) or None
        when = _when(loss_at)
        season_day = (when or now).date()
        season = _season(season_day, crop)
        season_year = _season_year(season, season_day)
        place = ", ".join(x for x in (district, state) if x) or BLANK
        coords = f"{float(lat):.5f}, {float(lon):.5f}" if lat is not None and lon is not None else None
        try:
            from utils.voice_replies import crop_name
        except Exception:  # noqa: BLE001
            crop_name = None  # type: ignore[assignment]
        tl = lang if lang in LABELS else "en"

        def one(lg: str) -> str:
            crop_w = (crop_name(crop, lg) if crop_name and crop else crop) or None
            if crop_w and lg == "en":
                crop_w = crop_w[:1].upper() + crop_w[1:]
            return _text(lg, crop=crop_w, season=season, season_year=season_year, cause=cause or "unknown",
                         loss_day=(when.strftime("%d %b %Y") if lg == "en" else f"{when:%d/%m/%Y}") if when else None,
                         place=place, coords=coords, record_id=record_id,
                         reported=now.strftime("%d %b %Y, %H:%M") if lg == "en" else f"{now:%d/%m/%Y, %H:%M}")

        en = one("en")
        blanks = ["name", "mobile", "village_khasra", "account_or_policy", "area"] + ([] if crop else ["crop"])
        return {"text": one(tl), "text_en": en, "lang": tl, "helpline": HELPLINE, "blanks": blanks}
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Claim intimation skipped: {e}")
        return None


__all__ = ["build", "cause_from_words", "HELPLINE", "BLANK"]
