"""
Tests for the "sell or wait" market advisor (utils/market_data.py), the CSV
importer (scripts/import_market_csv.py) and the real price in the knowledge
agent. The network is always mocked.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from utils import market_data as md  # noqa: E402

YEARS = range(2018, 2026)


def make_series(pattern: dict[int, float], base: float = 2000.0, growth: float = 0.0,
                last: tuple[int, int] = (2025, 10)) -> dict[str, float]:
    """Monthly modal prices: base * (1+growth)^year * pattern[month], up to `last`."""
    out = {}
    for y in YEARS:
        for m in range(1, 13):
            if (y, m) > last:
                break
            out[f"{y}-{m:02d}"] = base * (1 + growth) ** (y - 2018) * pattern.get(m, 1.0)
    return out


RISE = {10: 0.95, 11: 0.98, 12: 1.02, 1: 1.05}   # October is the low; prices climb to January
FALL = {10: 1.05, 11: 1.00, 12: 0.97, 1: 0.95}   # October is the high; prices drop after


def current(price: float, as_of: str = "2025-10-30") -> dict:
    return {"price": price, "as_of": as_of, "level": "state", "source": "ceda"}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Empty cache dir and no snapshot; any real network call fails the test."""
    monkeypatch.setattr(md, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(md, "SNAPSHOT_PATH", tmp_path / "snapshot.json")
    monkeypatch.setattr(md, "_snapshot", None)
    monkeypatch.setattr(md, "_down_until", 0.0)

    def no_network(*a, **kw):
        raise AssertionError("network call in a test")

    import requests
    monkeypatch.setattr(requests, "get", no_network)
    monkeypatch.setattr(requests, "post", no_network)


# ── Seasonal band ────────────────────────────────────────────────────────────
def test_seasonal_band_removes_inflation():
    band = md.seasonal_band(make_series(RISE, growth=0.10))  # 10% a year inflation
    assert [b["month"] for b in band] == list(range(1, 13))
    by_month = {b["month"]: b for b in band}
    assert by_month[1]["median"] == pytest.approx(1.05, abs=0.002)
    assert by_month[10]["median"] == pytest.approx(0.95, abs=0.002)
    assert by_month[6]["median"] == pytest.approx(1.0, abs=0.002)
    assert all(b["p25"] <= b["median"] <= b["p75"] for b in band)


def test_seasonal_band_needs_enough_years_and_months():
    series = {t: v for t, v in make_series(RISE).items() if t >= "2023-01"}  # 2023, 2024, Jan-Oct 2025
    assert [b["month"] for b in md.seasonal_band(series)] == list(range(1, 11))  # Nov/Dec: only 2 years
    two_years = {t: v for t, v in series.items() if t >= "2024-01"}
    assert md.seasonal_band(two_years) == []                     # 2 years < MIN_YEARS
    sparse = {t: v for t, v in make_series(RISE).items() if t[5:7] in ("01", "02", "03")}
    assert md.seasonal_band(sparse) == []                        # 3 months a year: no reliable mean
    assert md.seasonal_band({}) == []


def test_outlook_typical_change():
    out = md.outlook(make_series(RISE), ref_month=10)
    assert [c["month"] for c in out["changes"]] == [11, 12, 1]
    assert out["best_month"] == 1 and out["months_ahead"] == 3
    assert out["typical_change_pct"] == pytest.approx((1.05 / 0.95 - 1) * 100, abs=0.1)


# ── Advice rules ─────────────────────────────────────────────────────────────
def test_advice_wait():
    a = md.advise("potato", make_series(RISE), current(1880), msp=None)
    assert a["usual_now"] == 1900
    assert a["advice"] == "wait" and a["wait_weeks"] == 13
    assert a["reasons"][0] == {"key": "reason_rise_ahead", "vars": {"pct": "11", "month": "1"}}
    assert a["reasons"][1] == {"key": "reason_below_usual", "vars": {"pct": "1", "month": "10"}}


def test_advice_sell_when_price_is_high():
    a = md.advise("potato", make_series(RISE), current(2100), msp=None)  # above the usual, so no wait
    assert a["advice"] == "sell" and a["wait_weeks"] is None
    assert a["reasons"] == [{"key": "reason_above_usual", "vars": {"pct": "11", "month": "10"}}]


def test_advice_sell_when_prices_usually_fall():
    a = md.advise("maize", make_series(FALL, base=3000), current(3000), msp=2400)
    assert a["advice"] == "sell"
    assert a["reasons"][-1] == {"key": "reason_fall_ahead", "vars": {"pct": "10", "month": "1"}}


def test_advice_sell_at_msp_comes_first():
    a = md.advise("rice", make_series(RISE), current(1880), msp=2369)  # would be "wait" otherwise
    assert a["advice"] == "sell_at_msp" and a["wait_weeks"] is None
    assert a["reasons"] == [{"key": "reason_below_msp", "vars": {"msp": "2369"}}]


def test_advice_sell_soon_for_perishables():
    a = md.advise("tomato", make_series(RISE), current(1880), msp=None)  # a rise ahead, but it won't keep
    assert a["advice"] == "sell_soon" and a["wait_weeks"] is None
    assert all(r["key"] != "reason_rise_ahead" for r in a["reasons"])


def test_advice_no_data():
    assert md.get_market_advice("apple", "Chhattisgarh", "Raipur")["advice"] == "no_data"
    assert md.get_market_advice("rice", "Atlantis")["advice"] == "no_data"
    # A mapped crop, but CEDA unreachable (offline, empty cache) and no snapshot
    advice = md.get_market_advice("rice", "Chhattisgarh", "Raipur", offline=True)
    assert advice["advice"] == "no_data" and advice["current"] is None and advice["msp"] == 2369


# ── get_market_advice with a mocked CEDA ─────────────────────────────────────
def _rows(series: dict[str, float], **extra) -> list[dict]:
    return [{"t": t, "p_modal": v, "p_min": v * 0.95, "p_max": v * 1.05, **extra} for t, v in series.items()]


def fake_ceda(calls: list):
    raipur, durg = make_series(RISE), make_series(RISE, base=2100)
    state = make_series(RISE, base=2050)

    def ceda_request(path, payload=None, *, offline=False):
        calls.append(payload)
        district_map = payload.get("chart_type") == "map"
        if payload["calculation_type"] == "m":
            if district_map:
                return (_rows(raipur, district_id=410, district="Raipur")
                        + _rows(durg, district_id=409, district="Durg"))
            return _rows(state)
        day = [("2025-10-29", 1870), ("2025-10-30", 1880)]
        if district_map:
            return [{"t": t, "p_modal": v, "district_id": 410, "district": "Raipur"} for t, v in day]
        return [{"t": t, "p_modal": v + 50} for t, v in day]

    return ceda_request


def test_get_market_advice_district_level(monkeypatch):
    calls = []
    monkeypatch.setattr(md, "ceda_request", fake_ceda(calls))
    a = md.get_market_advice("potato", "Chhattisgarh", "Raipur", today=date(2026, 10, 27))
    assert a["current"] == {"price": 1880, "as_of": "2025-10-30", "level": "district", "source": "ceda"}
    assert a["advice"] == "wait" and a["commodity"] == "Potato" and a["unit"] == "quintal"
    assert len(a["history"]) == 24 and a["history"][-1] == {"month": "2025-10", "modal": 1900}
    assert a["best_mandi"] == {"district": "Durg", "price": 1995}  # 5% above Raipur last month
    assert a["data_as_of"] == "2025-10-30" and a["sources"][0]["url"] == md.CEDA_BASE
    assert all(c["chart_type"] == "map" for c in calls)  # district data came from the fast map query
    assert calls[0]["start_date"] == "2017-01-01" and calls[0]["state_id"] == 22 and calls[0]["commodity_id"] == 24


def test_get_market_advice_state_level_when_district_unknown(monkeypatch):
    calls = []
    monkeypatch.setattr(md, "ceda_request", fake_ceda(calls))
    a = md.get_market_advice("potato", "Chhattisgarh", "Nowhere", today=date(2026, 10, 27))
    assert a["current"]["level"] == "state" and a["current"]["price"] == 1930
    assert a["best_mandi"] is None  # Durg's 1995 is only 2.4% above the state's 1948


def test_snapshot_used_when_ceda_unreachable(monkeypatch, tmp_path):
    monkeypatch.setattr(md, "ceda_request", lambda *a, **kw: None)
    entry = md.encode_series(make_series(RISE))
    entry.update(latest={"date": "2025-10-30", "modal": 1880}, source="ceda")
    md.SNAPSHOT_PATH.write_text(json.dumps({"series": {"Chhattisgarh": {"potato": entry}}}), encoding="utf-8")
    a = md.get_market_advice("potato", "Chhattisgarh", "Raipur")
    assert a["current"] == {"price": 1880, "as_of": "2025-10-30", "level": "state", "source": "ceda"}
    assert a["advice"] == "wait"


def test_newer_import_in_snapshot_wins(monkeypatch):
    monkeypatch.setattr(md, "ceda_request", fake_ceda([]))  # CEDA's state data ends 2025-10-30
    imported = {**make_series(RISE, base=2050), "2025-11": 2000.0}
    entry = md.encode_series(imported)
    entry.update(latest={"date": "2025-11-04", "modal": 1990}, source="import")
    md.SNAPSHOT_PATH.write_text(json.dumps({"series": {"Chhattisgarh": {"potato": entry}}}), encoding="utf-8")
    a = md.get_market_advice("potato", "Chhattisgarh", "Nowhere", today=date(2026, 10, 27))
    assert a["current"] == {"price": 1990, "as_of": "2025-11-04", "level": "state", "source": "import"}
    assert a["history"][-1] == {"month": "2025-11", "modal": 2000} and a["data_as_of"] == "2025-11-04"
    assert a["sources"] == [md.CEDA_SOURCE, md.IMPORT_SOURCE]


def test_disk_cache_and_offline(monkeypatch):
    import requests

    sent = []

    class Resp:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"data": [{"t": "2025-10", "p_modal": 1900}]}

    def post(url, json=None, headers=None, timeout=None):
        sent.append((url, json, headers))
        return Resp()

    monkeypatch.setattr(requests, "post", post)
    payload = {"state_id": 22, "commodity_id": 2}
    assert md.ceda_request("/api/prices", payload) == [{"t": "2025-10", "p_modal": 1900}]
    assert md.ceda_request("/api/prices", payload) == [{"t": "2025-10", "p_modal": 1900}]  # from the cache
    assert len(sent) == 1 and sent[0][0] == md.CEDA_BASE + "/api/prices"
    assert "FasalClinic" in sent[0][2]["User-Agent"]
    assert md.ceda_request("/api/prices", {"state_id": 9}, offline=True) is None  # offline: no request
    assert len(sent) == 1


def test_network_failure_falls_back_and_backs_off(monkeypatch):
    import requests

    tries = []

    def post(*a, **kw):
        tries.append(1)
        raise requests.ConnectionError("down")

    monkeypatch.setattr(requests, "post", post)
    assert md.ceda_request("/api/prices", {"state_id": 22}) is None
    assert md.ceda_request("/api/prices", {"state_id": 23}) is None
    assert len(tries) == 1  # after a failure CEDA is left alone for a while


# ── CSV importer ─────────────────────────────────────────────────────────────
def test_csv_column_detection():
    from import_market_csv import detect_columns

    gov = detect_columns(["State", "District", "Market", "Commodity", "Variety", "Grade", "Arrival_Date",
                          "Min_x0020_Price", "Max_x0020_Price", "Modal_x0020_Price"])
    assert gov == {"state": "State", "district": "District", "market": "Market", "commodity": "Commodity",
                   "variety": "Variety", "date": "Arrival_Date", "min": "Min_x0020_Price",
                   "max": "Max_x0020_Price", "modal": "Modal_x0020_Price"}
    aikosh = detect_columns(["State Name", "District Name", "Market Name", "Commodity", "Variety", "Grade",
                             "Arrival_Date", "Min_Price", "Max_Price", "Modal_Price"])
    assert aikosh["state"] == "State Name" and aikosh["modal"] == "Modal_Price" and aikosh["market"] == "Market Name"
    labelled = detect_columns(["state", "district", "commodity", "arrival_date", "Min Price (Rs./Quintal)",
                               "Max Price (Rs./Quintal)", "Modal Price (Rs./Quintal)"])
    assert labelled["modal"] == "Modal Price (Rs./Quintal)" and labelled["min"] == "Min Price (Rs./Quintal)"
    ceda = detect_columns(["t", "state_name", "district_name", "cmdty", "p_min", "p_max", "p_modal"])
    assert (ceda["date"], ceda["state"], ceda["commodity"], ceda["modal"]) == ("t", "state_name", "cmdty", "p_modal")
    with pytest.raises(ValueError):
        detect_columns(["State", "Commodity", "Arrival_Date"])  # no modal price


def test_csv_import_merges_into_snapshot(tmp_path):
    from import_market_csv import import_files

    entry = md.encode_series(make_series(RISE))
    entry.update(latest={"date": "2025-10-30", "modal": 1880}, source="ceda")
    snap_path = tmp_path / "snap.json"
    snap_path.write_text(json.dumps({"series": {"Chhattisgarh": {"rice": entry}}}), encoding="utf-8")
    csv_path = tmp_path / "Agmarknet_Price_Report.csv"
    csv_path.write_text(
        "State,District,Market,Commodity,Variety,Grade,Arrival_Date,"
        "Min_x0020_Price,Max_x0020_Price,Modal_x0020_Price\n"
        "Chhattisgarh,Raipur,Raipur,Paddy(Dhan)(Common),Common,FAQ,03/11/2025,2000,2100,2050\n"
        "Chhattisgarh,Raipur,Abhanpur,Paddy(Dhan)(Common),Common,FAQ,03/11/2025,1900,2000,1950\n"
        "Chhattisgarh,Bastar,Jagdalpur,Paddy(Dhan)(Common),Common,FAQ,04/11/2025,2100,2300,2200\n"
        "Chhattisgarh,Raipur,Raipur,Onion,Red,FAQ,04/11/2025,800,1200,1000\n"
        "Assam,Kamrup,Guwahati,Paddy(Dhan)(Common),Common,FAQ,04/11/2025,1800,1900,1850\n"
        "Chhattisgarh,Raipur,Raipur,Banana,Robusta,FAQ,04/11/2025,800,1200,1000\n",
        encoding="utf-8")
    result = import_files([csv_path], snap_path)
    info = result["files"][0]
    assert info["rows"] == 6 and info["used"] == 4  # Assam and banana are not ours
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    rice = snap["series"]["Chhattisgarh"]["rice"]
    assert rice["latest"] == {"date": "2025-11-04", "modal": 2200} and rice["source"] == "import"
    months = md.decode_series(rice)
    assert months["2025-11"] == pytest.approx((2050 + 1950 + 2200) / 3, abs=0.5)  # stored as whole rupees
    assert months["2025-10"] == pytest.approx(1900)
    assert set(snap["districts"]["Chhattisgarh"]) == {"Raipur", "Jagdalpur"}  # Bastar is our Jagdalpur
    assert snap["districts"]["Chhattisgarh"]["Raipur"]["rice"]["latest"] == {"date": "2025-11-03", "modal": 2000}
    assert snap["series"]["Chhattisgarh"]["onion"]["source"] == "import"
    assert snap["imports"][0]["file"] == csv_path.name


# ── Knowledge agent: real prices, not random ─────────────────────────────────
def test_knowledge_agent_price_is_real_not_random(monkeypatch):
    import random

    from agents import knowledge_agent as ka

    advice = md.empty_advice("rice", "Chhattisgarh", "Raipur")
    advice.update(current={"price": 1999, "as_of": "2025-10-30", "level": "district", "source": "ceda"},
                  advice="sell_at_msp", history=[{"month": "2025-09", "modal": 1977}, {"month": "2025-10", "modal": 2013}])
    seen = []

    def fake_advice(crop, state=None, district=None, *, offline=False, today=None):
        seen.append((crop, state, district, offline))
        return advice

    monkeypatch.setattr(ka.market_data, "get_market_advice", fake_advice)
    monkeypatch.setattr(random, "uniform", lambda *a: pytest.fail("random price"))
    prices = [ka._get_market_price("rice", 21.25, 81.63, False) for _ in range(3)]
    assert [p["modal_price"] for p in prices] == [1999, 1999, 1999]
    p = prices[0]
    assert p["msp"] == 2369 and p["source"] == "ceda" and p["as_of"] == "2025-10-30" and p["mandi"] == "Raipur"
    assert p["advice"] == "sell_at_msp" and p["price_trend"] == "stable"
    assert seen[0] == ("rice", "Chhattisgarh", "Raipur", False)  # nearest district from lat/lon

    no_data = ka._get_market_price("apple", 21.25, 81.63, True, advice=md.empty_advice("apple", "Chhattisgarh"))
    assert no_data["modal_price"] is None and no_data["msp"] is None and no_data["source"] == "none"


def test_knowledge_market_crop_choice():
    from agents.knowledge_agent import _market_crop

    assert _market_crop({"crop_type": "rice", "disease_prediction": {"label": "rice_blast"}}) == "rice"
    assert _market_crop({"crop_type": "uncertain", "detected_crop": "wheat",
                         "disease_prediction": {"label": "uncertain_detection"}}) == "wheat"
    assert _market_crop({"disease_prediction": {"label": "unknown"}}) is None


def test_output_and_pdf_cope_with_no_price(tmp_path):
    from agents.output_agent import _format_response
    from utils.pdf_audit import generate_audit_pdf

    market = {"crop": "rice", "modal_price": None, "msp": 2369, "mandi": None, "source": "none"}
    state = {"disease_prediction": {"label": "rice_blast", "confidence": 0.9},
             "knowledge": {"weather": {"temp_c": 30, "rain_mm": 0}, "market": market,
                           "market_advice": md.empty_advice("rice")},
             "recommendations": [], "treatment": "", "compliance": {"allowed": True, "disclaimers": []}}
    text = _format_response(state, "en")
    assert "None" not in text and "Market Price" not in text
    pdf = generate_audit_pdf({"market": market, "weather": {"temp_c": 30}}, output_dir=str(tmp_path))
    assert Path(pdf).read_bytes()[:4] == b"%PDF"
