"""
Storm check: was there hail, a thunderstorm, very heavy rain or a damaging wind in the farmer's
district in the last 3 days (or is one coming in the next 2)? Feeds the crop-loss flow: "There was a
hailstorm in your area on 11 December. Did your crop get damaged? Send photos and I'll help with the
insurance claim."

Data: Open-Meteo forecast API with past_days=3 (free, no key), daily weather_code (WMO: 95
thunderstorm, 96/99 thunderstorm with hail), precipitation_sum and wind_gusts_10m_max, cached 1 h
through utils.weather_risk's cache. Thresholds follow IMD's daily rain categories (heavy >= 64.5 mm,
very heavy >= 115.6 mm) and a damaging-gust threshold of 60 km/h.

PMFBY: localized damage (hail, inundation, cloudburst) and post-harvest losses must be reported
within 72 hours, to the insurer, bank, agriculture office or the crop insurance helpline 14447.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))
HELPLINE = "14447"
PORTAL = "https://pmfby.gov.in"
REPORT_HOURS = 72
HEAVY_RAIN_MM = 64.5
GUST_KMH = 60.0
HAIL_CODES = frozenset({96, 99})
THUNDER_CODES = frozenset({95})
PAST_DAYS = 3
TTL_S = 3600
# Most serious first: the one the notice names
KIND_ORDER = ("hail", "heavy_rain", "strong_wind", "thunderstorm")

NOTICE: dict[str, dict[str, str]] = {
    "en": {
        "hail": "There was a hailstorm in {place} on {date}.",
        "heavy_rain": "There was very heavy rain in {place} on {date}.",
        "strong_wind": "There were strong winds in {place} on {date}.",
        "thunderstorm": "There was a thunderstorm in {place} on {date}.",
        "ask": "Did your crop get damaged? Send photos of the damaged crop and I will help you with the insurance claim. Report within 72 hours, or call 14447.",
        "coming": "A {what} is likely in {place} on {date}. Protect harvested crop and avoid spraying.",
    },
    "hi": {
        "hail": "{date} को {place} में ओलावृष्टि हुई थी।",
        "heavy_rain": "{date} को {place} में बहुत भारी बारिश हुई थी।",
        "strong_wind": "{date} को {place} में तेज़ आंधी चली थी।",
        "thunderstorm": "{date} को {place} में आंधी-तूफान आया था।",
        "ask": "क्या आपकी फसल को नुकसान हुआ? खराब फसल की फोटो भेजिए, मैं बीमा क्लेम में मदद करूँगा। 72 घंटे के अंदर सूचना दें, या 14447 पर कॉल करें।",
        "coming": "{date} को {place} में {what} की आशंका है। कटी फसल को ढककर रखें और छिड़काव न करें।",
    },
    "hne": {
        "hail": "{date} के {place} म ओला गिरे रहिस।",
        "heavy_rain": "{date} के {place} म अब्बड़ भारी पानी गिरे रहिस।",
        "strong_wind": "{date} के {place} म तेज़ आंधी चले रहिस।",
        "thunderstorm": "{date} के {place} म आंधी-तूफान आए रहिस।",
        "ask": "का तुंहर फसल के नुकसान होइस? खराब फसल के फोटो भेजव, मैं बीमा क्लेम म मदद करहूँ। 72 घंटा के भीतर बताव, या 14447 म फोन करव।",
        "coming": "{date} के {place} म {what} के डर हे। कटे फसल ल ढांक के राखव अउ दवा झन छिड़कव।",
    },
    "mr": {
        "hail": "{date} रोजी {place} येथे गारपीट झाली.",
        "heavy_rain": "{date} रोजी {place} येथे अतिवृष्टी झाली.",
        "strong_wind": "{date} रोजी {place} येथे जोरदार वारे वाहिले.",
        "thunderstorm": "{date} रोजी {place} येथे वादळी पाऊस झाला.",
        "ask": "तुमच्या पिकाचे नुकसान झाले का? खराब पिकाचे फोटो पाठवा, मी विमा दाव्यासाठी मदत करेन. 72 तासांत कळवा, किंवा 14447 वर कॉल करा.",
        "coming": "{date} रोजी {place} येथे {what} होण्याची शक्यता आहे. काढलेले पीक झाकून ठेवा आणि फवारणी टाळा.",
    },
}
COMING_WORD = {
    "en": {"hail": "hailstorm", "heavy_rain": "very heavy rain", "strong_wind": "strong wind", "thunderstorm": "thunderstorm"},
    "hi": {"hail": "ओलावृष्टि", "heavy_rain": "भारी बारिश", "strong_wind": "तेज़ आंधी", "thunderstorm": "आंधी-तूफान"},
    "hne": {"hail": "ओला", "heavy_rain": "भारी पानी", "strong_wind": "तेज़ आंधी", "thunderstorm": "आंधी-तूफान"},
    "mr": {"hail": "गारपीट", "heavy_rain": "अतिवृष्टी", "strong_wind": "जोरदार वारे", "thunderstorm": "वादळी पाऊस"},
}

CLAIM_STEPS: dict[str, list[str]] = {
    "en": [
        "Take 4-5 clear photos of the damaged field, close up and wide.",
        "Report within 72 hours: call 14447 or tell your bank, insurer or agriculture office.",
        "Keep ready: Aadhaar, bank passbook, land record (khasra/7-12) and sowing details or policy number.",
        "Note the date and cause of damage (hail, rain, wind).",
    ],
    "hi": [
        "खराब खेत की 4-5 साफ़ फोटो लें, पास से और दूर से।",
        "72 घंटे के अंदर सूचना दें: 14447 पर कॉल करें या बैंक, बीमा कंपनी या कृषि कार्यालय को बताएँ।",
        "तैयार रखें: आधार, बैंक पासबुक, ज़मीन का रिकॉर्ड (खसरा) और बुवाई की जानकारी या पॉलिसी नंबर।",
        "नुकसान की तारीख और कारण (ओला, बारिश, आंधी) लिख लें।",
    ],
}


def _date_words(iso: str, lang: str) -> str:
    try:
        from utils.voice_replies import spoken_date
        return spoken_date(iso, lang)
    except Exception:  # noqa: BLE001
        return iso


def _location(state: Any, district: Any) -> dict[str, Any] | None:
    try:
        from utils.weather_risk import _location as wr_location
        return wr_location(state, district, None, None)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Storm check: no location for {state}/{district}: {e}")
        return None


def fetch_days(lat: float, lon: float, offline: bool = False) -> list[dict[str, Any]]:
    """[{date, code, rain_mm, gust_kmh}] for the past 3 days, today and the next 2."""
    from utils import weather_risk as wr
    lat1, lon1 = round(float(lat), 1), round(float(lon), 1)
    params = {"latitude": lat1, "longitude": lon1, "daily": "weather_code,precipitation_sum,wind_gusts_10m_max",
              "past_days": PAST_DAYS, "forecast_days": 3, "timezone": "Asia/Kolkata"}
    blob = wr._fetch(wr.FORECAST_URL, params, f"storm_{lat1}_{lon1}", TTL_S, offline)
    daily = ((blob or {}).get("data") or {}).get("daily") or {}
    days = []
    for i, d in enumerate(daily.get("time") or []):
        def at(key: str) -> Any:
            vals = daily.get(key) or []
            return vals[i] if i < len(vals) else None
        days.append({"date": d, "code": at("weather_code"), "rain_mm": at("precipitation_sum"),
                     "gust_kmh": at("wind_gusts_10m_max")})
    return days


def events_from(days: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Damaging-weather events, one per day and kind."""
    out = []
    for d in days:
        code = d.get("code")
        rain, gust = d.get("rain_mm"), d.get("gust_kmh")
        if code in HAIL_CODES:
            out.append({"date": d["date"], "kind": "hail", "value": None, "unit": None})
        elif code in THUNDER_CODES:
            out.append({"date": d["date"], "kind": "thunderstorm", "value": None, "unit": None})
        if isinstance(rain, (int, float)) and rain >= HEAVY_RAIN_MM:
            out.append({"date": d["date"], "kind": "heavy_rain", "value": round(float(rain)), "unit": "mm"})
        if isinstance(gust, (int, float)) and gust >= GUST_KMH:
            out.append({"date": d["date"], "kind": "strong_wind", "value": round(float(gust)), "unit": "km/h"})
    return out


def _rank(e: dict[str, Any]) -> int:
    return KIND_ORDER.index(e["kind"]) if e["kind"] in KIND_ORDER else len(KIND_ORDER)


def hours_left(event_date: str | None, now: datetime | None = None) -> int | None:
    """Hours left in the 72-hour window, counted from the end of the event day (None if no event)."""
    if not event_date:
        return None
    try:
        day = date.fromisoformat(event_date)
    except ValueError:
        return None
    now = now or datetime.now(IST)
    end = datetime(day.year, day.month, day.day, 23, 59, tzinfo=IST) + timedelta(hours=REPORT_HOURS)
    return max(0, int((end - now).total_seconds() // 3600))


def check(state: Any = None, district: Any = None, lang: str = "en", *, offline: bool = False,
          today: date | None = None, days: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """{"events", "past", "coming", "notice", "hours_left", "deadline", "place", ...}. Never raises."""
    lang = (lang or "en").lower()
    tl = lang if lang in NOTICE else "en"
    loc = _location(state, district)
    place = (loc or {}).get("district") or (str(district).strip() if district else None) or \
        (str(state).strip() if state else None)
    result: dict[str, Any] = {"events": [], "past": [], "coming": [], "notice": None, "hours_left": None,
                              "deadline": None, "place": place, "helpline": HELPLINE, "portal": PORTAL,
                              "steps": CLAIM_STEPS.get(lang) or CLAIM_STEPS["en"], "notice_lang": tl}
    try:
        if days is None:
            if not loc:
                return result
            days = fetch_days(loc["lat"], loc["lon"], offline=offline)
        events = events_from(days)
    except Exception as e:  # noqa: BLE001 - a missing storm check never breaks a reply
        logger.warning(f"Storm check failed for {place}: {e}")
        return result
    today_s = (today or datetime.now(IST).date()).isoformat()
    past = sorted([e for e in events if e["date"] <= today_s], key=lambda e: (_rank(e), e["date"]))
    coming = sorted([e for e in events if e["date"] > today_s], key=lambda e: (_rank(e), e["date"]))
    result.update(events=events, past=past, coming=coming)
    words = NOTICE[tl]
    place_w = place or ""
    try:
        from utils.voice_replies import place_name
        place_w = place_name(place, tl) or place_w
    except Exception:  # noqa: BLE001
        pass
    if past:
        top = past[0]
        latest_day = max(e["date"] for e in past if e["kind"] == top["kind"])
        left = hours_left(latest_day)
        result["hours_left"] = left
        d = date.fromisoformat(latest_day)
        result["deadline"] = (datetime(d.year, d.month, d.day, 23, 59, tzinfo=IST)
                              + timedelta(hours=REPORT_HOURS)).isoformat()
        result["notice"] = " ".join([words[top["kind"]].format(place=place_w, date=_date_words(latest_day, tl)),
                                     words["ask"]])
    elif coming:
        top = coming[0]
        result["notice"] = words["coming"].format(what=COMING_WORD[tl][top["kind"]], place=place_w,
                                                  date=_date_words(top["date"], tl))
    return result


__all__ = ["check", "events_from", "hours_left", "fetch_days", "HELPLINE", "CLAIM_STEPS"]
