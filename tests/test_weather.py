"""
Tests for weather risk alerts (utils/weather_risk.py), the rain outlook and irrigation plan
(utils/water.py) and GET /api/weather-advice. The network is always mocked.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from utils import water  # noqa: E402
from utils import weather_risk as wr  # noqa: E402

D0 = date(2026, 10, 27)


def rec(i: int = 0, tmax=30.0, tmin=18.0, rain=0.0, chance=10.0, rh=40.0, rh90=0, wind=10.0, et0=4.0, sm=None):
    """One daily record, as utils.weather_risk.daily_records builds them."""
    return {"date": (D0 + timedelta(days=i)).isoformat(), "rain_mm": rain, "rain_chance": chance, "tmax": tmax,
            "tmin": tmin, "tmean": (tmax + tmin) / 2, "et0": et0, "wind_max": wind, "rh_mean": rh,
            "rh90_hours": rh90, "soil_moisture": sm}


def week(n_hits: int, hit: dict, base: dict | None = None, days: int = 7, start: int = 0) -> list[dict]:
    """`days` records; days start..start+n_hits-1 have `hit` weather, the rest `base`."""
    base = base or {}
    return [rec(i, **(hit if start <= i < start + n_hits else base)) for i in range(days)]


def threats(crop, days):
    return {a["threat"]: a for a in wr.risk_alerts(crop, days)}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(wr, "CACHE_DIR", tmp_path / "weather")
    monkeypatch.setattr(wr, "_down_until", 0.0)

    def no_network(*a, **kw):
        raise AssertionError("network call in a test")

    import requests
    monkeypatch.setattr(requests, "get", no_network)


# ── Rules: each fires, at the right level, and does not fire otherwise ────────
RULE_CASES = [
    # threat, crop, weather on a risky day, risky days needed, a near miss
    ("blast", "rice", {"tmin": 22, "rh": 92}, 2, {"tmin": 22, "rh": 85}),
    ("blast", "ragi", {"tmin": 24, "rh": 70, "rain": 6}, 2, {"tmin": 27, "rh": 95}),
    ("brown_spot", "rice", {"tmax": 30, "rh": 82}, 3, {"tmax": 33, "rh": 82}),
    ("blb", "rice", {"tmax": 32, "tmin": 24, "rain": 15, "wind": 25}, 1, {"tmax": 32, "tmin": 24, "rain": 15, "wind": 15}),
    ("early_blight", "tomato", {"tmax": 27, "rh": 85}, 3, {"tmax": 31, "rh": 85}),
    ("early_blight", "potato", {"tmax": 25, "rh": 80}, 3, {"tmax": 25, "rh": 75}),
    ("yellow_rust", "wheat", {"tmax": 16, "tmin": 6, "rh": 88}, 3, {"tmax": 22, "tmin": 8, "rh": 88}),
    ("powdery_mildew", "wheat", {"tmax": 26, "tmin": 14, "rh": 65}, 3, {"tmax": 26, "tmin": 14, "rh": 65, "rain": 3}),
    ("powdery_mildew", "grape", {"tmax": 24, "tmin": 16, "rh": 55}, 3, {"tmax": 24, "tmin": 16, "rh": 80}),
    ("whitefly", "cotton", {"tmax": 35}, 4, {"tmax": 35, "rain": 5}),
    ("whitefly", "chilli", {"tmax": 33, "rain": 1}, 4, {"tmax": 31}),
    ("armyworm", "maize", {"tmax": 33, "tmin": 23}, 4, {"tmax": 33, "tmin": 23, "rain": 8}),
    ("bollworm", "cotton", {"tmax": 31, "rh": 75}, 3, {"tmax": 31, "rh": 65}),
]


@pytest.mark.parametrize("threat,crop,hit,need,miss", RULE_CASES)
def test_rule_fires_and_levels(threat, crop, hit, need, miss):
    alert = threats(crop, week(need, hit)).get(threat)
    assert alert is not None, f"{threat} should fire on {need} risky days"
    assert alert["level"] == "medium" and alert["crop"] == crop
    assert alert["from"] == D0.isoformat() and alert["to"] == (D0 + timedelta(days=need - 1)).isoformat()
    assert alert["reasons"][0]["vars"]["days"] == str(need) and alert["action"]["key"] == f"act_{threat}"
    assert alert["type"] == ("pest" if threat in ("whitefly", "armyworm", "bollworm") else "disease")
    high = -(-3 * need // 2)  # ceil(1.5 x the day threshold)
    assert threats(crop, week(high, hit))[threat]["level"] == "high"


@pytest.mark.parametrize("threat,crop,hit,need,miss", RULE_CASES)
def test_rule_does_not_fire(threat, crop, hit, need, miss):
    assert threat not in threats(crop, week(need - 1, hit)), "one day short"
    assert threat not in threats(crop, week(7, miss)), "near-miss weather"


def test_rules_are_per_crop():
    humid = week(7, {"tmin": 22, "tmax": 28, "rh": 95})
    assert "blast" in threats("rice", humid) and "blast" not in threats("wheat", humid)
    assert "late_blight" not in threats("rice", humid)


def test_late_blight_hutton_needs_consecutive_days():
    damp = {"tmin": 12, "tmax": 20, "rh": 88, "rh90": 7}
    two_in_a_row = week(2, damp, start=2)
    alert = threats("potato", two_in_a_row)["late_blight"]
    assert (alert["from"], alert["to"], alert["level"]) == ("2026-10-29", "2026-10-30", "medium")
    assert alert["action"] == {"key": "act_late_blight", "vars": {"date": "2026-10-29"}}
    assert threats("tomato", week(3, damp))["late_blight"]["level"] == "high"
    apart = [rec(i, **(damp if i in (0, 2, 4) else {})) for i in range(7)]   # 3 damp days, none in a row
    assert "late_blight" not in threats("potato", apart)
    assert "late_blight" not in threats("potato", week(7, {"tmin": 8, "rh90": 10}))   # too cold
    assert "late_blight" not in threats("potato", week(7, {"tmin": 12, "rh90": 5}))   # not wet enough


def test_heat_frost_heavy_rain():
    hot = threats("rice", week(1, {"tmax": 41}, start=3))["heat"]
    assert hot["level"] == "medium" and hot["type"] == "weather" and hot["reasons"][0]["vars"]["temp"] == "41"
    assert threats("rice", week(1, {"tmax": 46}))["heat"]["level"] == "high"   # wide margin
    assert threats("maize", week(2, {"tmax": 41}))["heat"]["level"] == "high"  # 1.5x the day threshold
    assert "heat" not in threats("rice", week(7, {"tmax": 39.9}))

    cold = threats("wheat", week(1, {"tmin": 3.5, "tmax": 18}))["frost"]
    assert cold["level"] == "medium" and cold["action"] == {"key": "act_frost", "vars": {"date": "2026-10-27"}}
    assert threats("potato", week(1, {"tmin": 1.5}))["frost"]["level"] == "high"
    assert "frost" not in threats("wheat", week(7, {"tmin": 4.5}))
    assert "frost" not in threats("rice", week(7, {"tmin": 1}))                # not a frost-prone crop here

    one_day = threats("cotton", week(1, {"rain": 70}, start=1))["heavy_rain"]
    assert one_day["level"] == "medium" and (one_day["from"], one_day["to"]) == ("2026-10-28", "2026-10-28")
    assert one_day["reasons"] == [{"key": "why_heavy_rain", "vars": {"mm": "70", "date": "2026-10-28"}}]
    assert one_day["action"] == {"key": "act_heavy_rain", "vars": {"date": "2026-10-29"}}
    three_days = [rec(i, rain=r) for i, r in enumerate([0, 40, 35, 30, 0, 0, 0])]
    alert = threats("rice", three_days)["heavy_rain"]
    assert (alert["from"], alert["to"]) == ("2026-10-28", "2026-10-30")
    assert alert["reasons"] == [{"key": "why_rain_3days", "vars": {"mm": "105", "from": "2026-10-28", "to": "2026-10-30"}}]
    both = threats("rice", [rec(i, rain=r) for i, r in enumerate([0, 70, 40, 0, 0, 0, 0])])["heavy_rain"]
    assert [r["key"] for r in both["reasons"]] == ["why_heavy_rain", "why_rain_3days"]
    assert threats("rice", week(1, {"rain": 120}))["heavy_rain"]["level"] == "high"
    assert threats("rice", [rec(i, rain=r) for i, r in enumerate([60, 60, 40, 0, 0, 0, 0])])["heavy_rain"]["level"] == "high"
    assert "heavy_rain" not in threats("rice", week(1, {"rain": 60}))
    assert "heavy_rain" not in threats("rice", [rec(i, rain=r) for i, r in enumerate([30, 30, 30, 0, 30, 30, 0])])


def test_alerts_sorted_and_limited_to_7_days():
    days = [rec(i) for i in range(10)]
    days[5].update(tmax=42)                                  # heat (medium) on day 5
    for i in (1, 2, 3):                                      # blast (high) from day 1
        days[i].update(tmin=22, rh_mean=95)
    days[2].update(rain_mm=130)                              # heavy rain (high) on day 2
    days[8].update(tmax=47)                                  # beyond the 7-day window
    order = [(a["threat"], a["level"]) for a in wr.risk_alerts("rice", days)]
    assert order == [("blast", "high"), ("heavy_rain", "high"), ("brown_spot", "medium"), ("heat", "medium")]
    assert wr.risk_alerts("rice", [rec(i) for i in range(7)]) == []
    assert wr.alert_counts({"alerts": wr.risk_alerts("rice", days)}) == {"high": 2, "medium": 2}


def test_every_action_passes_compliance_and_banned_text_is_replaced(monkeypatch):
    from utils.i18n import WEB_STRINGS

    actions = {r.action for r in wr.RULES} | {"act_heat", "act_frost", "act_heavy_rain", "act_ask_kvk"}
    for key in actions:
        assert wr.action_is_compliant({"key": key, "vars": {"date": "2026-10-27"}}, "rice"), key
    monkeypatch.setitem(WEB_STRINGS["en"], "act_blast", "Spray endosulfan 35 EC before {date}.")
    alert = threats("rice", week(2, {"tmin": 22, "rh": 92}))["blast"]
    assert alert["action"] == {"key": "act_ask_kvk", "vars": {}}


def test_every_emitted_key_has_a_string_with_matching_placeholders():
    """Reasons, actions, advice, plan and summary keys exist in WEB_STRINGS and get exactly their vars."""
    import re

    from utils.i18n import WEB_STRINGS

    items = []
    for threat, crop, hit, need, _ in RULE_CASES:
        items += [x for a in wr.risk_alerts(crop, week(need, hit)) for x in a["reasons"] + [a["action"]]]
    extreme = [rec(0, tmax=44, tmin=3, rain=70), rec(1, rain=40), rec(2, rain=30, tmin=2)] + [rec(i) for i in range(3, 7)]
    for crop in ("wheat", "potato"):
        items += [x for a in wr.risk_alerts(crop, extreme) for x in a["reasons"] + [a["action"]]]
    rain = water.rain_outlook([rec(i, rain=0) for i in range(10)], 20.0, 100.0, date(2026, 7, 1))
    items += rain["advice"] + [rain["vs_normal"], water.rain_outlook([], 150.0, 100.0, D0)["vs_normal"]]
    for days in ([rec(i, et0=6) for i in range(10)], [rec(i, rain=9, chance=80) for i in range(10)]):
        plan = water.irrigation_plan("tomato", days)
        items += [plan["summary"]] + [{"key": p["reason_key"], "vars": {}} for p in plan["plan"]]
    skip = [rec(i, et0=6) for i in range(10)]
    skip[4].update(rain_mm=60, rain_chance=90)
    items.append(water.irrigation_plan("tomato", skip)["summary"])
    items.append(water.irrigation_plan("rice", skip)["summary"])
    keys = {x["key"] for x in items}
    assert {"why_heavy_rain", "why_rain_3days", "why_heat", "why_cold", "act_frost", "skip_rain", "irrigate_on",
            "no_water_needed", "paddy_water", "rain_below_normal", "rain_above_normal", "dry_varieties"} <= keys
    for x in items:
        text = WEB_STRINGS["en"].get(x["key"])
        assert text, f"no string for {x['key']}"
        assert sorted(re.findall(r"\{(\w+)\}", text)) == sorted(x["vars"]), x


# ── Rain outlook ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("pct,category", [
    (60, "large_excess"), (200, "large_excess"), (59, "excess"), (20, "excess"), (19.6, "excess"),
    (19, "normal"), (0, "normal"), (-19, "normal"), (-19.4, "normal"), (-20, "deficient"), (-59, "deficient"),
    (-60, "large_deficient"), (-100, "large_deficient"), (None, None),
])
def test_imd_category_bounds(pct, category):
    assert water.imd_category(pct) == category


def test_rain_outlook_and_dry_spell():
    dry = [rec(i, rain=1.0) for i in range(10)]
    out = water.rain_outlook(dry, 30.0, 100.0, date(2026, 7, 10))
    assert (out["departure_pct"], out["category"], out["dry_spell"]) == (-70, "large_deficient", True)
    assert [a["key"] for a in out["advice"]] == ["dry_mulch", "dry_protect", "dry_delay_sowing",
                                                 "dry_varieties"]               # July: sowing advice too
    assert out["vs_normal"] == {"key": "rain_below_normal", "vars": {"pct": "70"}}
    monsoon_dry = water.rain_outlook(dry, 100.0, 100.0, date(2026, 8, 5))       # normal so far, 7 dry days ahead
    assert monsoon_dry["category"] == "normal" and monsoon_dry["dry_spell"] is True
    assert [a["key"] for a in monsoon_dry["advice"]] == ["dry_mulch", "dry_protect"]
    assert monsoon_dry["vs_normal"] == {"key": "rain_above_normal", "vars": {"pct": "0"}}
    assert water.rain_outlook(dry, 100.0, 100.0, date(2026, 11, 5))["dry_spell"] is False   # not Jun-Sep
    six_dry = [rec(i, rain=0 if i % 7 else 5) for i in range(10)]
    assert water.rain_outlook(six_dry, 100.0, 100.0, date(2026, 8, 5))["dry_spell"] is False
    deficient = water.rain_outlook(dry, 60.0, 100.0, date(2026, 10, 27))
    assert deficient["category"] == "deficient" and deficient["dry_spell"] is True
    relief = [rec(i, rain=10.0) for i in range(10)]                             # 70 mm coming
    assert water.rain_outlook(relief, 60.0, 100.0, date(2026, 10, 27))["dry_spell"] is False
    assert water.rain_outlook(dry, 0.0, 5.0, date(2026, 12, 1))["dry_spell"] is False      # tiny dry-season normal
    wet = water.rain_outlook(dry, 180.0, 100.0, date(2026, 10, 27))
    assert (wet["departure_pct"], wet["category"], wet["advice"]) == (80, "large_excess", [])
    assert wet["vs_normal"] == {"key": "rain_above_normal", "vars": {"pct": "80"}}
    none = water.rain_outlook(dry, None, None, date(2026, 10, 27))
    assert none["departure_pct"] is None and none["category"] is None and none["past30_mm"] is None
    assert none["vs_normal"] is None


# ── Irrigation (FAO-56 balance) ──────────────────────────────────────────────
def test_irrigation_irrigates_when_deficit_exceeds_raw():
    days = [rec(i, et0=6.0) for i in range(10)]          # tomato mid: ETc 6.9 mm/day, loam RAW 45, start 22.5
    out = water.irrigation_plan("tomato", days)
    actions = [p["action"] for p in out["plan"]]
    assert actions == ["none", "none", "none", "irrigate", "none", "none", "none"] and len(out["plan"]) == 7
    # one watering refills at most RAW (45 mm on loam); the 5 mm left comes back at the next watering
    assert out["next"] == {"date": "2026-10-30", "amount_mm": 45, "litres_per_acre": 45 * 4047}
    assert out["plan"][3] == {"date": "2026-10-30", "action": "irrigate", "amount_mm": 45, "reason_key": "water_dry"}
    assert out["summary"] == {"key": "irrigate_on", "vars": {"day": "2026-10-30", "mm": "45", "litres": "182115"}}
    assert (out["soil"], out["stage"], out["paddy"]) == ("loam", "mid", False)


def test_irrigation_skips_when_rain_is_coming():
    days = [rec(i, et0=6.0) for i in range(10)]
    days[4].update(rain_mm=15.0, rain_chance=70.0)       # rain the day after the deficit crosses RAW
    out = water.irrigation_plan("tomato", days)
    assert out["plan"][3]["action"] == "skip_rain" and out["plan"][3]["reason_key"] == "water_rain_soon"
    assert out["summary"]["key"] in ("skip_rain", "irrigate_on")
    if out["next"] is None:
        assert out["summary"] == {"key": "skip_rain", "vars": {"day": "2026-10-31"}}
    unlikely = [rec(i, et0=6.0) for i in range(10)]
    unlikely[4].update(rain_mm=15.0, rain_chance=40.0)   # < 60% chance: still irrigate
    assert water.irrigation_plan("tomato", unlikely)["plan"][3]["action"] == "irrigate"
    far = [rec(i, et0=6.0) for i in range(10)]
    far[6].update(rain_mm=30.0, rain_chance=90.0)        # 3 days later: too far to wait for
    assert water.irrigation_plan("tomato", far)["plan"][3]["action"] == "irrigate"


def test_irrigation_none_needed_and_soil_start():
    wet = [rec(i, et0=4.0, rain=8.0, chance=80) for i in range(10)]
    out = water.irrigation_plan("wheat", wet)
    assert {p["action"] for p in out["plan"]} == {"none"} and out["next"] is None
    assert out["summary"] == {"key": "no_water_needed", "vars": {}}
    days = [rec(i, et0=5.0) for i in range(10)]
    assert water.irrigation_plan("maize", days, soil_moisture=0.13)["plan"][0]["action"] == "irrigate"  # at wilting point
    assert water.start_deficit("loam", 0.30) == 0 and water.start_deficit("loam", None) == 22.5
    assert water.start_deficit("clay", 0.40) == 0 and water.start_deficit("sandy", 0.06) == 50
    sandy = water.irrigation_plan("maize", days, soil="sandy")
    assert sandy["soil"] == "sandy" and sandy["next"]["date"] < water.irrigation_plan("maize", days, soil="clay")["next"]["date"]
    assert water.irrigation_plan("maize", days, soil="rocky", stage="??")["soil"] == "loam"
    assert water.kc_for("maize", "early") < water.kc_for("maize", "mid") and water.kc_for("unknown") == 1.0


def test_paddy_uses_standing_water_not_the_balance():
    out = water.irrigation_plan("rice", [rec(i, et0=8.0) for i in range(10)])
    assert out["paddy"] is True and out["next"] is None and out["summary"] == {"key": "paddy_water", "vars": {}}
    assert [p["action"] for p in out["plan"]] == ["none"] * 7
    assert {p["reason_key"] for p in out["plan"]} == {"paddy_water"}


# ── Open-Meteo client, endpoint, offline ─────────────────────────────────────
def om_forecast(start: date, n: int = 10, **weather) -> dict:
    """An Open-Meteo forecast response with the same weather every day."""
    w = {"tmax": 31.0, "tmin": 23.0, "rain": 0.0, "chance": 20, "et0": 5.0, "wind": 12.0, "rh": 92, "sm": 0.2} | weather
    dates = [(start + timedelta(days=i)).isoformat() for i in range(n)]
    hours = [f"{d}T{h:02d}:00" for d in dates for h in range(24)]
    return {
        "current": {"temperature_2m": 29.5, "precipitation": 0.0, "relative_humidity_2m": 70, "wind_speed_10m": 9.0},
        "daily": {"time": dates, "precipitation_sum": [w["rain"]] * n, "precipitation_probability_max": [w["chance"]] * n,
                  "temperature_2m_max": [w["tmax"]] * n, "temperature_2m_min": [w["tmin"]] * n,
                  "et0_fao_evapotranspiration": [w["et0"]] * n, "wind_speed_10m_max": [w["wind"]] * n},
        "hourly": {"time": hours, "relative_humidity_2m": [w["rh"]] * len(hours),
                   "temperature_2m": [w["tmax"]] * len(hours), "soil_moisture_3_to_9cm": [w["sm"]] * len(hours)},
    }


class FakeOpenMeteo:
    """requests.get stand-in: forecast + ERA5 archive (2 mm/day in past years, 0.5 mm/day this year)."""

    def __init__(self, today: date, **weather):
        self.today, self.weather, self.calls = today, weather, []

    def __call__(self, url, params=None, timeout=None, headers=None):
        self.calls.append(url)
        assert "FasalClinic" in headers["User-Agent"] and timeout
        if "archive" in url:
            start, end = date.fromisoformat(params["start_date"]), date.fromisoformat(params["end_date"])
            days = [(start + timedelta(days=i)) for i in range((end - start).days + 1)]
            rain = [0.5 if d > self.today - timedelta(days=40) else 2.0 for d in days]
            body = {"daily": {"time": [d.isoformat() for d in days], "precipitation_sum": rain}}
        else:
            assert params["forecast_days"] == 10 and params["timezone"] == "Asia/Kolkata"
            assert "soil_moisture_3_to_9cm" in params["hourly"] and "et0_fao_evapotranspiration" in params["daily"]
            body = om_forecast(self.today, **self.weather)

        class Resp:
            status_code = 200

            def raise_for_status(self):
                pass

            def json(self):
                return body

        return Resp()


def today_ist() -> date:
    return datetime.now(wr.IST).date()


def test_weather_advice_end_to_end(monkeypatch):
    import requests

    fake = FakeOpenMeteo(today_ist())
    monkeypatch.setattr(requests, "get", fake)
    a = wr.get_weather_advice("rice", "Chhattisgarh", "Raipur")
    assert a["available"] is True and a["crop"] == "rice" and a["age_hours"] == 0.0
    assert a["location"] == {"district": "Raipur", "lat": 21.25, "lon": 81.63}
    assert len(a["days"]) == 7 and set(a["days"][0]) == {"date", "rain_mm", "rain_chance", "tmax", "tmin"}
    assert {x["threat"] for x in a["alerts"]} == {"blast", "brown_spot"}      # warm humid nights all week
    assert a["rain"]["past30_mm"] == 15.0 and a["rain"]["normal30_mm"] == 60.0
    assert (a["rain"]["departure_pct"], a["rain"]["category"]) == (-75, "large_deficient")
    assert a["irrigation"]["paddy"] is True and a["sources"][0] == wr.OPEN_METEO_SOURCE and len(a["sources"]) == 2
    calls = len(fake.calls)                                                      # forecast, past 30, 10-year normal
    assert calls == 3
    again = wr.get_weather_advice("tomato", district="Raipur")                   # all from the cache now
    assert len(fake.calls) == calls and again["irrigation"]["paddy"] is False and again["crop"] == "tomato"
    gps = wr.get_weather_advice("wheat", lat=30.9, lon=75.86)
    assert gps["location"]["district"] == "Ludhiana" and gps["available"] is True
    assert wr.get_weather_advice("rice")["available"] is False                    # no place at all


def test_offline_uses_cached_forecast_with_its_age(monkeypatch):
    import requests

    fake = FakeOpenMeteo(today_ist())
    monkeypatch.setattr(requests, "get", fake)
    wr.get_weather_advice("maize", district="Davangere")
    blob = json.loads(wr._cache_file("forecast_14.5_75.9").read_text(encoding="utf-8"))
    blob["fetched_at"] = time.time() - 5 * 3600                                  # 5 h old: past the 3 h TTL
    wr._cache_file("forecast_14.5_75.9").write_text(json.dumps(blob), encoding="utf-8")
    n = len(fake.calls)
    a = wr.get_weather_advice("maize", district="Davangere", offline=True)
    assert len(fake.calls) == n                                                  # offline: no request
    assert a["available"] is True and a["age_hours"] == pytest.approx(5.0, abs=0.1)
    assert wr.get_weather_advice("maize", district="Mysuru", offline=True)["available"] is False  # nothing cached


def test_network_failure_falls_back_to_stale_cache(monkeypatch):
    import requests

    monkeypatch.setattr(requests, "get", FakeOpenMeteo(today_ist()))
    wr.get_forecast(21.25, 81.63)
    blob = json.loads(wr._cache_file("forecast_21.2_81.6").read_text(encoding="utf-8"))
    blob["fetched_at"] = time.time() - 8 * 3600
    wr._cache_file("forecast_21.2_81.6").write_text(json.dumps(blob), encoding="utf-8")
    tries = []

    def down(*a, **kw):
        tries.append(1)
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(requests, "get", down)
    fc = wr.get_forecast(21.25, 81.63)
    assert fc is not None and time.time() - fc["fetched_at"] > 7 * 3600
    assert wr.get_forecast(12.97, 77.59) is None and len(tries) == 1           # backs off after a failure


def test_knowledge_agent_reuses_one_forecast(monkeypatch):
    import requests

    from agents import knowledge_agent as ka

    fake = FakeOpenMeteo(today_ist(), rain=3.0)
    monkeypatch.setattr(requests, "get", fake)
    monkeypatch.delenv("OPENWEATHER_API_KEY", raising=False)
    fc = wr.get_forecast(21.25, 81.63)
    weather = ka._fetch_weather(21.25, 81.63, False, forecast=fc)
    assert weather["source"] == "open-meteo" and weather["temp_c"] == 29.5 and weather["forecast_3day_rain"] == 9.0
    advice = wr.get_weather_advice("rice", "Chhattisgarh", "Raipur", lat=21.25, lon=81.63, forecast=fc)
    assert advice["available"] is True
    assert sum(1 for u in fake.calls if u == wr.FORECAST_URL) == 1               # one forecast call in all
    offline = ka._fetch_weather(21.25, 81.63, True)                              # offline: the cached forecast
    assert offline["source"] == "offline_cache" and offline["temp_c"] == 29.5


def test_weather_advice_endpoint(monkeypatch, tmp_path):
    import requests

    from fastapi.testclient import TestClient
    from web import server

    monkeypatch.setattr(requests, "get", FakeOpenMeteo(today_ist(), tmax=33.0, tmin=22.0, rh=60, et0=6.0, sm=None))
    client = TestClient(server.create_app(stream_fn=lambda **kw: iter(()), mount_classic=False, warmup=False))
    body = client.get("/api/weather-advice?crop=tomato&state=Karnataka&district=Kolar&lat=13.14&lon=78.13"
                      "&soil=sandy&stage=late&lang=kn").json()
    assert body["available"] is True and body["location"] == {"district": "Kolar", "lat": 13.14, "lon": 78.13}
    assert set(body) >= {"available", "as_of", "location", "days", "alerts", "rain", "irrigation", "sources"}
    assert {a["threat"] for a in body["alerts"]} == {"whitefly"}                  # hot and dry all week
    irr = body["irrigation"]
    assert (irr["soil"], irr["stage"], irr["paddy"]) == ("sandy", "late", False) and len(irr["plan"]) == 7
    assert irr["next"] and irr["summary"]["key"] == "irrigate_on"
    gps = client.get("/api/weather-advice?crop=wheat&lat=30.9&lon=75.86").json()
    assert gps["location"] == {"district": "Ludhiana", "lat": 30.9, "lon": 75.86}
    unknown = client.get("/api/weather-advice?crop=tomato&state=Karnataka&district=Kolar").json()
    assert unknown["location"]["district"] == "Bengaluru"                          # not in our list: state's first
    none = client.get("/api/weather-advice?crop=rice").json()
    assert none["available"] is False and none["alerts"] == [] and none["irrigation"]["paddy"] is True
