"""
Weather risk alerts (#4) and the weather-advice object (docs/WEATHER_AND_WATER.md, sections 1, 2, 5).

Data: Open-Meteo (free, no key). The 10-day forecast (daily + hourly) is cached for 3 h in
data/weather/cache/; rain over the last 30 days and its 10-year normal come from the ERA5
archive (the normal is cached for 30 days per location rounded to 0.1 degree). Offline, or
when Open-Meteo is unreachable, the last cached forecast is served with its age, else
available: false.

Alerts are deterministic rules over the next 7 days, one rule set per crop. Every action is
screened by the compliance agent's banned/restricted-chemical check.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import statistics
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from utils import water

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "data" / "weather" / "cache"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
USER_AGENT = "FasalClinic/1.0 (crop advisor for Indian farmers; caches responses, credits Open-Meteo)"
TIMEOUT = (4, 10)
FORECAST_TTL_S = 3 * 3600
PAST_TTL_S = 3 * 3600
NORMAL_TTL_S = 30 * 86400
RETRY_AFTER_S = 300
IST = timezone(timedelta(hours=5, minutes=30))
NORMAL_YEARS = 10
ALERT_DAYS = 7

DAILY_VARS = ("precipitation_sum", "precipitation_probability_max", "temperature_2m_max", "temperature_2m_min",
              "et0_fao_evapotranspiration", "wind_speed_10m_max")
HOURLY_VARS = ("relative_humidity_2m", "temperature_2m", "soil_moisture_3_to_9cm")
CURRENT_VARS = ("temperature_2m", "precipitation", "relative_humidity_2m", "wind_speed_10m")
OPEN_METEO_SOURCE = {"name": "Open-Meteo", "url": "https://open-meteo.com"}
ERA5_SOURCE = {"name": "ERA5 reanalysis (Copernicus), via Open-Meteo: past 30 days and normal",
               "url": "https://open-meteo.com/en/docs/historical-weather-api"}

CROP_ALIASES = {
    "paddy": "rice", "dhan": "rice", "corn": "maize", "cornmaize": "maize", "maizemaize": "maize",
    "pepper": "chilli", "pepperbell": "chilli", "bellpepper": "chilli", "capsicum": "chilli", "chili": "chilli",
    "mirchi": "chilli", "grapes": "grape", "peas": "pea", "fingermillet": "ragi", "soyabean": "soybean",
}

_down_until = 0.0


def normalize_crop(crop: Any) -> str | None:
    key = re.sub(r"[^a-z]", "", str(crop or "").lower())
    return CROP_ALIASES.get(key, key) or None


# ── Open-Meteo client (disk-cached) ──────────────────────────────────────────
def _cache_file(name: str) -> Path:
    return CACHE_DIR / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', name)}.json"


def _read(name: str) -> dict | None:
    try:
        blob = json.loads(_cache_file(name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return blob if isinstance(blob, dict) and isinstance(blob.get("data"), dict) else None


def _write(name: str, blob: dict) -> None:
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        file = _cache_file(name)
        tmp = file.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(blob, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, file)
    except OSError as e:
        logger.warning(f"Weather cache write failed: {e}")


def _fetch(url: str, params: dict[str, Any], name: str, ttl: float, offline: bool,
           valid: Callable[[dict], bool] | None = None) -> dict | None:
    """{"fetched_at": epoch s, "data": json}: fresh cache, else network, else (offline/failure) stale cache."""
    global _down_until
    cached = _read(name)
    usable = cached if cached and (valid is None or valid(cached)) else None
    if usable and time.time() - float(usable.get("fetched_at", 0)) <= ttl:
        return usable
    if offline or time.time() < _down_until:
        return usable
    try:
        import requests

        resp = requests.get(url, params=params, timeout=TIMEOUT,
                            headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        if resp.status_code >= 500:
            raise ConnectionError(f"HTTP {resp.status_code}")
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, dict) or data.get("error"):
            raise ValueError(f"unexpected response {str(data)[:120]}")
    except Exception as e:  # noqa: BLE001 - fall back to the stale cache
        if getattr(e, "response", None) is None:  # network error, timeout or 5xx
            _down_until = time.time() + RETRY_AFTER_S
        logger.warning(f"Open-Meteo {url.split('/')[2]} failed: {e}; using cached data")
        return usable
    blob = {"fetched_at": time.time(), "params": params, "data": data}
    _write(name, blob)
    return blob


def get_forecast(lat: float, lon: float, offline: bool = False) -> dict | None:
    """10-day forecast for the point (rounded to 0.1 degree): {"fetched_at", "data"} or None."""
    lat1, lon1 = round(float(lat), 1), round(float(lon), 1)
    params = {"latitude": lat1, "longitude": lon1, "daily": ",".join(DAILY_VARS), "hourly": ",".join(HOURLY_VARS),
              "current": ",".join(CURRENT_VARS), "forecast_days": 10, "timezone": "Asia/Kolkata"}
    return _fetch(FORECAST_URL, params, f"forecast_{lat1}_{lon1}", FORECAST_TTL_S, offline)


def _shift_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 February
        return d.replace(year=d.year + years, day=28)


def _daily_rain(blob: dict | None) -> dict[str, float | None]:
    daily = ((blob or {}).get("data") or {}).get("daily") or {}
    return dict(zip(daily.get("time") or [], daily.get("precipitation_sum") or []))


def _window_sum(rain: dict[str, float | None], start: date, days: int = 30) -> float | None:
    values = [rain.get((start + timedelta(days=i)).isoformat()) for i in range(days)]
    have = [v for v in values if v is not None]
    return sum(have) if len(have) >= days - 3 else None


def rain_history(lat: float, lon: float, offline: bool = False, today: date | None = None
                 ) -> tuple[float | None, float | None]:
    """(rain over the last 30 days, mean of the same window over the previous 10 years), mm."""
    today = today or datetime.now(IST).date()
    lat1, lon1 = round(float(lat), 1), round(float(lon), 1)
    start = today - timedelta(days=30)
    base = {"latitude": lat1, "longitude": lon1, "daily": "precipitation_sum", "timezone": "Asia/Kolkata"}
    past = _fetch(ARCHIVE_URL, {**base, "start_date": start.isoformat(), "end_date": (today - timedelta(days=1)).isoformat()},
                  f"past30_{lat1}_{lon1}_{today.isoformat()}", PAST_TTL_S, offline)
    past30 = _window_sum(_daily_rain(past), start)

    # One 10-year request per location, cached 30 days; it also covers the windows of the next 30 days.
    need_from, need_to = _shift_years(start, -NORMAL_YEARS), _shift_years(today, -1)

    def covers(blob: dict) -> bool:
        times = ((blob.get("data") or {}).get("daily") or {}).get("time") or []
        return bool(times) and times[0] <= need_from.isoformat() and times[-1] >= need_to.isoformat()

    normal_blob = _fetch(ARCHIVE_URL, {**base, "start_date": (need_from - timedelta(days=1)).isoformat(),
                                       "end_date": _shift_years(today + timedelta(days=30), -1).isoformat()},
                         f"normal_{lat1}_{lon1}", NORMAL_TTL_S, offline, valid=covers)
    rain = _daily_rain(normal_blob)
    sums = [s for y in range(1, NORMAL_YEARS + 1) if (s := _window_sum(rain, _shift_years(start, -y))) is not None]
    normal30 = sum(sums) / len(sums) if len(sums) >= NORMAL_YEARS - 3 else None
    return past30, normal30


def daily_records(forecast_json: dict) -> list[dict[str, Any]]:
    """Per-day weather from the Open-Meteo response: rain, chance, Tmax/Tmin/Tmean, ET0, wind, RH, soil moisture."""
    daily = forecast_json.get("daily") or {}
    hourly = forecast_json.get("hourly") or {}
    rh_by_day: dict[str, list[float]] = defaultdict(list)
    sm_by_day: dict[str, list[float]] = defaultdict(list)
    for t, rh, sm in zip(hourly.get("time") or [], hourly.get("relative_humidity_2m") or [],
                         hourly.get("soil_moisture_3_to_9cm") or []):
        if rh is not None:
            rh_by_day[t[:10]].append(float(rh))
        if sm is not None:
            sm_by_day[t[:10]].append(float(sm))
    records = []
    for i, day in enumerate(daily.get("time") or []):
        def val(key: str) -> float | None:
            seq = daily.get(key) or []
            v = seq[i] if i < len(seq) else None
            return float(v) if v is not None and math.isfinite(float(v)) else None

        tmax, tmin = val("temperature_2m_max"), val("temperature_2m_min")
        rh = rh_by_day.get(day) or []
        sm = sm_by_day.get(day) or []
        records.append({
            "date": day, "rain_mm": val("precipitation_sum"), "rain_chance": val("precipitation_probability_max"),
            "tmax": tmax, "tmin": tmin, "tmean": (tmax + tmin) / 2 if tmax is not None and tmin is not None else None,
            "et0": val("et0_fao_evapotranspiration"), "wind_max": val("wind_speed_10m_max"),
            "rh_mean": statistics.fmean(rh) if rh else None,
            "rh90_hours": sum(1 for x in rh if x >= 90) if rh else None,
            "soil_moisture": statistics.fmean(sm) if sm else None,
        })
    return records


# ── Rules (section 2) ────────────────────────────────────────────────────────
def _ge(x: float | None, v: float) -> bool:
    return x is not None and x >= v


def _lt(x: float | None, v: float) -> bool:
    return x is not None and x < v


def _within(x: float | None, lo: float, hi: float) -> bool:
    return x is not None and lo <= x <= hi


@dataclass(frozen=True)
class Rule:
    threat: str
    type: str                       # disease | pest | weather
    crops: frozenset[str]
    day: Callable[[dict], bool]     # does this day meet the rule's weather condition?
    min_days: int
    reason: str
    action: str
    consecutive: bool = False       # the days must be in a row (Hutton criteria)
    dated_action: bool = False      # the action says "before {date}" (the first risky day)


RULES: tuple[Rule, ...] = (
    Rule("blast", "disease", frozenset({"rice", "ragi"}),
         lambda d: _within(d["tmin"], 20, 26) and (_ge(d["rh_mean"], 90) or _ge(d["rain_mm"], 5)),
         2, "why_humid_nights", "act_blast", dated_action=True),
    Rule("brown_spot", "disease", frozenset({"rice"}),
         lambda d: _within(d["tmax"], 25, 32) and _ge(d["rh_mean"], 80), 3, "why_humid_days", "act_brown_spot"),
    Rule("blb", "disease", frozenset({"rice"}),
         lambda d: _ge(d["rain_mm"], 10) and _ge(d["wind_max"], 20) and _within(d["tmean"], 25, 34),
         1, "why_rain_wind", "act_blb"),
    Rule("late_blight", "disease", frozenset({"potato", "tomato"}),
         lambda d: _ge(d["tmin"], 10) and _ge(d["rh90_hours"], 6), 2, "why_humid_days", "act_late_blight",
         consecutive=True, dated_action=True),
    Rule("early_blight", "disease", frozenset({"tomato", "potato"}),
         lambda d: _within(d["tmax"], 24, 30) and _ge(d["rh_mean"], 80), 3, "why_humid_days", "act_early_blight",
         dated_action=True),
    Rule("yellow_rust", "disease", frozenset({"wheat"}),
         lambda d: _within(d["tmax"], 10, 20) and _ge(d["rh_mean"], 85), 3, "why_humid_days", "act_yellow_rust"),
    Rule("powdery_mildew", "disease", frozenset({"wheat", "pea", "grape"}),
         lambda d: _lt(d["rain_mm"], 1) and _within(d["tmean"], 15, 25) and _within(d["rh_mean"], 50, 75),
         3, "why_mild_dry", "act_powdery_mildew"),
    Rule("whitefly", "pest", frozenset({"tomato", "cotton", "chilli"}),
         lambda d: _ge(d["tmax"], 32) and _lt(d["rain_mm"], 2), 4, "why_hot_dry", "act_whitefly"),
    Rule("armyworm", "pest", frozenset({"maize"}),
         lambda d: _within(d["tmean"], 25, 32) and _lt(d["rain_mm"], 5), 4, "why_hot_dry", "act_armyworm"),
    Rule("bollworm", "pest", frozenset({"cotton"}),
         lambda d: _within(d["tmax"], 28, 35) and _ge(d["rh_mean"], 70), 3, "why_humid_days", "act_bollworm"),
)
HEAT_C, HEAT_HIGH_C = 40.0, 45.0                 # Tmax; 45 C is IMD's heat-wave threshold
FROST_C, FROST_HIGH_C = 4.0, 2.0                 # Tmin
FROST_CROPS = frozenset({"potato", "tomato", "wheat", "chilli"})
HEAVY_DAY_MM, HEAVY_3DAY_MM = 64.5, 100.0        # IMD "heavy"; 3-day total
HEAVY_HIGH_DAY_MM, HEAVY_HIGH_3DAY_MM = 115.6, 150.0  # IMD "very heavy"; 3-day total
THREAT_TYPES = {r.threat: r.type for r in RULES} | {"heat": "weather", "frost": "weather", "heavy_rain": "weather"}


def _high_threshold(min_days: int) -> int:
    return math.ceil(1.5 * min_days)


def _longest_run(flags: list[bool]) -> tuple[int, int]:
    """(length, start index) of the longest run of True."""
    best, best_start, run, start = 0, 0, 0, 0
    for i, f in enumerate(flags):
        if f:
            start = i if run == 0 else start
            run += 1
            if run > best:
                best, best_start = run, start
        else:
            run = 0
    return best, best_start


def _alert(crop: str, threat: str, level: str, first: str, last: str, reasons: list, action: dict) -> dict[str, Any]:
    return {"id": f"{crop}-{threat}-{first}", "crop": crop, "threat": threat, "type": THREAT_TYPES[threat],
            "level": level, "from": first, "to": last, "reasons": reasons, "action": action}


def _day_after(iso: str) -> str:
    return (date.fromisoformat(iso) + timedelta(days=1)).isoformat()


def _rule_alert(rule: Rule, crop: str, days: list[dict]) -> dict[str, Any] | None:
    flags = [rule.day(d) for d in days]
    if rule.consecutive:
        count, start = _longest_run(flags)
        hits = days[start:start + count]
    else:
        hits = [d for d, f in zip(days, flags) if f]
        count = len(hits)
    if count < rule.min_days:
        return None
    first, last = hits[0]["date"], hits[-1]["date"]
    level = "high" if count >= _high_threshold(rule.min_days) else "medium"
    action = {"key": rule.action, "vars": {"date": first} if rule.dated_action else {}}
    return _alert(crop, rule.threat, level, first, last,
                  [{"key": rule.reason, "vars": {"days": str(count), "from": first, "to": last}}], action)


def _heat_alert(crop: str, days: list[dict]) -> dict[str, Any] | None:
    hits = [d for d in days if _ge(d["tmax"], HEAT_C)]
    if not hits:
        return None
    peak = max(d["tmax"] for d in hits)
    level = "high" if len(hits) >= 2 or peak >= HEAT_HIGH_C else "medium"
    first, last = hits[0]["date"], hits[-1]["date"]
    return _alert(crop, "heat", level, first, last,
                  [{"key": "why_heat", "vars": {"days": str(len(hits)), "from": first, "to": last,
                                                "temp": str(int(round(peak)))}}],
                  {"key": "act_heat", "vars": {}})


def _frost_alert(crop: str, days: list[dict]) -> dict[str, Any] | None:
    if crop not in FROST_CROPS:
        return None
    hits = [d for d in days if d["tmin"] is not None and d["tmin"] <= FROST_C]
    if not hits:
        return None
    low = min(d["tmin"] for d in hits)
    level = "high" if len(hits) >= 2 or low <= FROST_HIGH_C else "medium"
    first, last = hits[0]["date"], hits[-1]["date"]
    return _alert(crop, "frost", level, first, last,
                  [{"key": "why_cold", "vars": {"days": str(len(hits)), "from": first, "to": last,
                                                "temp": str(int(round(low)))}}],
                  {"key": "act_frost", "vars": {"date": first}})


def _heavy_rain_alert(crop: str, days: list[dict]) -> dict[str, Any] | None:
    rain = [float(d["rain_mm"] or 0) for d in days]
    involved: set[int] = {i for i, r in enumerate(rain) if r >= HEAVY_DAY_MM}
    totals = [sum(rain[i:i + 3]) for i in range(max(0, len(rain) - 2))]
    for i, total in enumerate(totals):
        if total >= HEAVY_3DAY_MM:
            involved |= {j for j in range(i, i + 3) if rain[j] > 0}
    if not involved:
        return None
    lo, hi = min(involved), max(involved)
    wide = max(rain) >= HEAVY_HIGH_DAY_MM or (max(totals) if totals else 0) >= HEAVY_HIGH_3DAY_MM
    first, last = days[lo]["date"], days[hi]["date"]
    reasons = []
    wettest_day = max(range(len(rain)), key=lambda i: rain[i])
    if rain[wettest_day] >= HEAVY_DAY_MM:
        reasons.append({"key": "why_heavy_rain", "vars": {"mm": str(int(round(rain[wettest_day]))),
                                                          "date": days[wettest_day]["date"]}})
    if totals and max(totals) >= HEAVY_3DAY_MM:
        w = max(range(len(totals)), key=lambda i: totals[i])
        reasons.append({"key": "why_rain_3days", "vars": {"mm": str(int(round(totals[w]))), "from": days[w]["date"],
                                                          "to": days[w + 2]["date"]}})
    return _alert(crop, "heavy_rain", "high" if wide else "medium", first, last, reasons,
                  {"key": "act_heavy_rain", "vars": {"date": _day_after(last)}})


def action_is_compliant(action: dict, crop: str | None) -> bool:
    """The English action text passes the compliance agent's banned / restricted-chemical checks."""
    try:
        from agents.compliance_agent import _check_banned_substances, _check_crop_restrictions
        from utils.i18n import WEB_STRINGS

        text = WEB_STRINGS["en"][action["key"]].format(**action.get("vars") or {})
        return not _check_banned_substances(text) and not _check_crop_restrictions(text, crop or "any crop")
    except Exception as e:  # noqa: BLE001 - cannot verify: treat as not compliant
        logger.warning(f"Compliance check unavailable for {action.get('key')}: {e}")
        return False


SAFE_ACTION = {"key": "act_ask_kvk", "vars": {}}


def risk_alerts(crop: Any, days: list[dict]) -> list[dict[str, Any]]:
    """Alerts for the crop over the given days (the next 7), high first, then soonest."""
    key = normalize_crop(crop) or "any"
    days = days[:ALERT_DAYS]
    if not days:
        return []
    alerts = [a for rule in RULES if key in rule.crops and (a := _rule_alert(rule, key, days))]
    alerts += [a for a in (_heat_alert(key, days), _frost_alert(key, days), _heavy_rain_alert(key, days)) if a]
    for a in alerts:
        if not action_is_compliant(a["action"], key):
            logger.warning(f"Alert action {a['action']['key']} failed the compliance check; replaced")
            a["action"] = dict(SAFE_ACTION)
    return sorted(alerts, key=lambda a: (a["level"] != "high", a["from"]))


def alert_counts(advice: dict | None) -> dict[str, int]:
    alerts = (advice or {}).get("alerts") or []
    return {"high": sum(1 for a in alerts if a.get("level") == "high"),
            "medium": sum(1 for a in alerts if a.get("level") == "medium")}


# ── The weather-advice object (section 5) ────────────────────────────────────
def _location(state: Any, district: Any, lat: Any, lon: Any) -> dict[str, Any] | None:
    try:
        from utils.locations import DISTRICT_COORDS, INDIAN_LOCATIONS, find_coords
    except ImportError:
        DISTRICT_COORDS, INDIAN_LOCATIONS, find_coords = {}, {}, (lambda d: None)
    district_s = str(district).strip() if district else None
    try:
        lat_f, lon_f = float(lat), float(lon)
        ok = math.isfinite(lat_f) and math.isfinite(lon_f) and abs(lat_f) <= 90 and abs(lon_f) <= 180 \
            and not (lat_f == 0 and lon_f == 0)
    except (TypeError, ValueError):
        ok = False
    if ok:
        if not district_s and DISTRICT_COORDS:  # name the nearest district HQ, if within ~150 km
            name, (dlat, dlon) = min(DISTRICT_COORDS.items(),
                                     key=lambda kv: (kv[1][0] - lat_f) ** 2 + (kv[1][1] - lon_f) ** 2)
            district_s = name if math.hypot(dlat - lat_f, dlon - lon_f) * 111 <= 150 else None
        return {"district": district_s, "lat": round(lat_f, 4), "lon": round(lon_f, 4)}
    coords = find_coords(district_s) if district_s else None
    if coords is None and state:
        state_l = str(state).strip().lower()
        first = next((ds[0] for s, ds in INDIAN_LOCATIONS.items() if s.lower() == state_l and ds), None)
        if first:
            district_s, coords = first, find_coords(first)
    if coords is None:
        return None
    return {"district": district_s, "lat": float(coords[0]), "lon": float(coords[1])}


def empty_advice(crop: Any = None, location: dict | None = None, soil: Any = None, stage: Any = None) -> dict[str, Any]:
    key = normalize_crop(crop)
    return {
        "available": False, "crop": key, "as_of": None, "age_hours": None, "location": location,
        "days": [], "alerts": [],
        "rain": {"past30_mm": None, "normal30_mm": None, "departure_pct": None, "category": None,
                 "dry_spell": False, "advice": []},
        "irrigation": {"soil": soil if soil in water.RAW_MM else water.DEFAULT_SOIL,
                       "stage": stage if stage in water.STAGES else water.DEFAULT_STAGE,
                       "plan": [], "next": None, "summary": None, "paddy": key == "rice"},
        "sources": [OPEN_METEO_SOURCE],
    }


def get_weather_advice(crop: Any = None, state: Any = None, district: Any = None, lat: Any = None, lon: Any = None,
                       soil: Any = None, stage: Any = None, *, offline: bool = False, forecast: dict | None = None,
                       today: date | None = None) -> dict[str, Any]:
    """The weather-advice object of the API contract. Pass `forecast` (from get_forecast) to reuse a fetch."""
    location = _location(state, district, lat, lon)
    advice = empty_advice(crop, location, soil, stage)
    if location is None:
        return advice
    try:
        fc = forecast if forecast is not None else get_forecast(location["lat"], location["lon"], offline)
        if not fc:
            return advice
        today = today or datetime.now(IST).date()
        records = [r for r in daily_records(fc["data"]) if r["date"] >= today.isoformat()]  # a stale cache has past days
        if not records:
            return advice
        key = advice["crop"]
        past30, normal30 = rain_history(location["lat"], location["lon"], offline, today)
        fetched = datetime.fromtimestamp(float(fc["fetched_at"]), IST)
        advice.update({
            "available": True,
            "as_of": fetched.isoformat(timespec="minutes"),
            "age_hours": round((time.time() - float(fc["fetched_at"])) / 3600, 1),
            "days": [{k: (round(r[k], 1) if isinstance(r[k], float) else r[k])
                      for k in ("date", "rain_mm", "rain_chance", "tmax", "tmin")} for r in records[:ALERT_DAYS]],
            "alerts": risk_alerts(key, records),
            "rain": water.rain_outlook(records, past30, normal30, today),
            "irrigation": water.irrigation_plan(key, records, advice["irrigation"]["soil"], advice["irrigation"]["stage"],
                                                soil_moisture=records[0]["soil_moisture"]),
            "sources": [OPEN_METEO_SOURCE] + ([ERA5_SOURCE] if past30 is not None else []),
        })
    except Exception as e:  # noqa: BLE001 - weather advice is optional; never break the pipeline
        logger.warning(f"Weather advice failed for {crop}/{location}: {e}", exc_info=True)
        return empty_advice(crop, location, soil, stage)
    return advice


__all__ = ["get_forecast", "rain_history", "daily_records", "risk_alerts", "alert_counts", "get_weather_advice",
           "empty_advice", "action_is_compliant", "normalize_crop", "RULES", "CACHE_DIR"]
