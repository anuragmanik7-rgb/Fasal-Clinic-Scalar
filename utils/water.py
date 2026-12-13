"""
Rain outlook (#3) and irrigation advice (#2): docs/WEATHER_AND_WATER.md sections 3 and 4.

Pure functions over the daily forecast records built by utils.weather_risk.daily_records
({"date", "rain_mm", "rain_chance", "tmax", "tmin", "et0", "soil_moisture", ...}).
Every text item is a string key plus vars (utils/i18n.py); dates are ISO.
"""
from __future__ import annotations

from datetime import date
from typing import Any

LITRES_PER_MM_ACRE = 4047
EFFECTIVE_RAIN = 0.8                                   # effective rain = 0.8 x forecast rain
RAW_MM = {"sandy": 25, "loam": 45, "clay": 60}         # readily available water by soil
DEFAULT_SOIL, DEFAULT_STAGE = "loam", "mid"
STAGES = ("early", "mid", "late")
DEPLETION_P = 0.5                                      # FAO-56 p: RAW = p x TAW
# Volumetric water content (m3/m3) at field capacity and wilting point, for the start deficit
SOIL_FC_WP = {"sandy": (0.15, 0.06), "loam": (0.30, 0.13), "clay": (0.40, 0.22)}
SKIP_RAIN_MM, SKIP_RAIN_CHANCE, SKIP_LOOKAHEAD_DAYS = 10.0, 60.0, 2
PLAN_DAYS = 7

# FAO-56 Table 12 crop coefficients (initial, mid-season, late season)
KC: dict[str, tuple[float, float, float]] = {
    "rice": (1.05, 1.20, 0.75), "wheat": (0.30, 1.15, 0.40), "maize": (0.30, 1.20, 0.60),
    "tomato": (0.60, 1.15, 0.80), "potato": (0.50, 1.15, 0.75), "cotton": (0.35, 1.18, 0.60),
    "soybean": (0.40, 1.15, 0.50), "groundnut": (0.40, 1.15, 0.60), "sugarcane": (0.40, 1.25, 0.75),
    "ragi": (0.30, 1.00, 0.30), "onion": (0.70, 1.05, 0.75), "chilli": (0.60, 1.05, 0.90),
    "pea": (0.50, 1.15, 1.10), "grape": (0.30, 0.85, 0.45),
}
KC_DEFAULT = (0.50, 1.00, 0.70)

# IMD rainfall departure categories (per cent, rounded to a whole number as IMD reports them)
DRY_DAY_MM, DRY_SPELL_DAYS, MONSOON_MONTHS = 2.5, 7, (6, 7, 8, 9)
SOWING_MONTHS = (6, 7)          # kharif sowing: when "delay sowing" / "short-duration varieties" apply
MIN_NORMAL_MM = 10.0            # below this 30-day normal a departure category says nothing about drought
RELIEF_MM = 25.0                # this much rain forecast in the next 7 days ends a deficit-based dry spell


def imd_category(departure_pct: float | None) -> str | None:
    """large_excess >= +60, excess +20..+59, normal -19..+19, deficient -20..-59, large_deficient <= -60."""
    if departure_pct is None:
        return None
    p = round(departure_pct)
    if p >= 60:
        return "large_excess"
    if p >= 20:
        return "excess"
    if p >= -19:
        return "normal"
    if p >= -59:
        return "deficient"
    return "large_deficient"


def _longest_dry_run(days: list[dict]) -> int:
    best = run = 0
    for d in days:
        rain = d.get("rain_mm")
        run = run + 1 if rain is not None and rain < DRY_DAY_MM else 0
        best = max(best, run)
    return best


def rain_outlook(days: list[dict], past30_mm: float | None, normal30_mm: float | None, today: date) -> dict[str, Any]:
    """The "rain" block: last 30 days vs normal (IMD category), dry spell and its advice."""
    departure = None
    if past30_mm is not None and normal30_mm:
        departure = round((past30_mm - normal30_mm) / normal30_mm * 100)
    category = imd_category(departure)
    dry_forecast = today.month in MONSOON_MONTHS and _longest_dry_run(days) >= DRY_SPELL_DAYS
    rain_next7 = sum(float(d.get("rain_mm") or 0) for d in days[:7])
    dry_category = (category in ("deficient", "large_deficient") and rain_next7 < RELIEF_MM
                    and normal30_mm is not None and normal30_mm >= MIN_NORMAL_MM)
    dry_spell = bool(dry_forecast or dry_category)
    advice: list[dict[str, Any]] = []
    if dry_spell:
        advice = [{"key": "dry_mulch", "vars": {}}, {"key": "dry_protect", "vars": {}}]
        if today.month in SOWING_MONTHS:
            advice += [{"key": "dry_delay_sowing", "vars": {}}, {"key": "dry_varieties", "vars": {}}]
    return {
        "past30_mm": round(past30_mm, 1) if past30_mm is not None else None,
        "normal30_mm": round(normal30_mm, 1) if normal30_mm is not None else None,
        "departure_pct": departure,
        "vs_normal": ({"key": "rain_above_normal" if departure >= 0 else "rain_below_normal",
                       "vars": {"pct": str(abs(departure))}} if departure is not None else None),
        "category": category,
        "dry_spell": dry_spell,
        "advice": advice,
    }


def kc_for(crop: str | None, stage: str = DEFAULT_STAGE) -> float:
    ini, mid, late = KC.get(crop or "", KC_DEFAULT)
    return {"early": ini, "mid": mid, "late": late}.get(stage, mid)


def start_deficit(soil: str, soil_moisture: float | None) -> float:
    """Root-zone deficit (mm) on day 1: from the 3-9 cm soil moisture when known, else half of RAW."""
    raw = RAW_MM[soil]
    if soil_moisture is None:
        return raw / 2
    fc, wp = SOIL_FC_WP[soil]
    fraction = min(1.0, max(0.0, (fc - float(soil_moisture)) / (fc - wp)))
    return fraction * raw / DEPLETION_P  # share of the total available water (TAW = RAW / p) used up


def _plan_entry(day: str, action: str, amount: int, reason: str) -> dict[str, Any]:
    return {"date": day, "action": action, "amount_mm": amount, "reason_key": reason}


def irrigation_plan(crop: str | None, days: list[dict], soil: str | None = None, stage: str | None = None,
                    soil_moisture: float | None = None) -> dict[str, Any]:
    """FAO-56 water balance over the next 7 days (days may hold more, for the 2-day rain look-ahead).

    Each day: deficit += Kc x ET0 - 0.8 x rain (never below 0). Irrigate (back to field capacity)
    on the first day the deficit exceeds RAW, unless >= 10 mm of rain with >= 60% chance is
    forecast within the next 2 days. Paddy: standing water and AWD instead of the balance.
    """
    soil = soil if soil in RAW_MM else DEFAULT_SOIL
    stage = stage if stage in STAGES else DEFAULT_STAGE
    plan_days = days[:PLAN_DAYS]
    if crop == "rice":
        return {"soil": soil, "stage": stage, "paddy": True, "next": None,
                "plan": [_plan_entry(d["date"], "none", 0, "paddy_water") for d in plan_days],
                "summary": {"key": "paddy_water", "vars": {}}}

    raw, kc = RAW_MM[soil], kc_for(crop, stage)
    deficit = start_deficit(soil, soil_moisture)
    plan, first_irrigation, first_skip = [], None, None
    for i, d in enumerate(plan_days):
        deficit = max(0.0, deficit + kc * float(d.get("et0") or 0) - EFFECTIVE_RAIN * float(d.get("rain_mm") or 0))
        if deficit <= raw:
            plan.append(_plan_entry(d["date"], "none", 0, "water_ok"))
            continue
        rain_day = next((x for x in days[i + 1:i + 1 + SKIP_LOOKAHEAD_DAYS]
                         if float(x.get("rain_mm") or 0) >= SKIP_RAIN_MM
                         and float(x.get("rain_chance") or 0) >= SKIP_RAIN_CHANCE), None)
        if rain_day:
            first_skip = first_skip or rain_day["date"]
            plan.append(_plan_entry(d["date"], "skip_rain", 0, "water_rain_soon"))
            continue
        # One watering refills at most the readily available water (45 mm on loam): a dry December soil's
        # whole shortfall in one go would waterlog the field; the next watering simply comes sooner
        amount = int(round(min(deficit, raw)))
        deficit = max(0.0, deficit - amount)
        plan.append(_plan_entry(d["date"], "irrigate", amount, "water_dry"))
        if first_irrigation is None:
            first_irrigation = {"date": d["date"], "amount_mm": amount, "litres_per_acre": amount * LITRES_PER_MM_ACRE}

    if first_irrigation:
        summary = {"key": "irrigate_on", "vars": {"day": first_irrigation["date"], "mm": str(first_irrigation["amount_mm"]),
                                                  "litres": str(first_irrigation["litres_per_acre"])}}
    elif first_skip:
        summary = {"key": "skip_rain", "vars": {"day": first_skip}}
    else:
        summary = {"key": "no_water_needed", "vars": {}}
    return {"soil": soil, "stage": stage, "paddy": False, "plan": plan, "next": first_irrigation, "summary": summary}


__all__ = ["imd_category", "rain_outlook", "irrigation_plan", "kc_for", "start_deficit", "RAW_MM", "KC",
           "LITRES_PER_MM_ACRE"]
