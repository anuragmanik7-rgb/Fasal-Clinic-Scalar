"""
Tests for live mandi prices (utils/live_prices.py), the live overlay in
market_data.get_market_advice and market_data.fair_price_verdict.
The network is always mocked; no real key is used.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from utils import live_prices as lp  # noqa: E402
from utils import market_data as md  # noqa: E402

FAKE_KEY = "test-key-not-real"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Empty caches, no snapshot, no key; any real network call fails the test."""
    monkeypatch.setattr(md, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(md, "SNAPSHOT_PATH", tmp_path / "snapshot.json")
    monkeypatch.setattr(md, "_snapshot", None)
    monkeypatch.setattr(md, "_down_until", 0.0)
    monkeypatch.setattr(lp, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.delenv(lp.ENV_KEY, raising=False)
    lp.clear_cache()

    def no_network(*a, **kw):
        raise AssertionError("network call in a test")

    import requests
    monkeypatch.setattr(requests, "get", no_network)
    monkeypatch.setattr(requests, "post", no_network)
    yield
    lp.clear_cache()


def rec(district, market, modal, day="12/12/2026", commodity="Soyabean", **kw):
    return {"state": "Madhya Pradesh", "district": district, "market": market, "commodity": commodity,
            "variety": kw.get("variety", "Yellow"), "grade": "FAQ", "arrival_date": day,
            "min_price": kw.get("min_price", modal), "max_price": kw.get("max_price", modal), "modal_price": modal}


class FakeResp:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def json(self):
        return self.body


# ── Parsing ──────────────────────────────────────────────────────────────────
def test_parse_records_dates_numbers_and_missing_fields():
    rows = lp.parse_records([
        rec("Indore", "Indore APMC", "7,150", min_price="6900.00", max_price=""),
        rec("Indore", "Mhow APMC", 7000, day="2026-12-11"),
        {"district": "Indore", "market": "X", "commodity": "Soyabean", "arrival_date": "12/12/2026"},  # no modal
        rec("Indore", "Y", "NR"),                         # non-numeric modal
        rec("Indore", "Z", 7100, day="sometime"),         # bad date
        rec("Indore", "W", 0),                            # zero price
        rec("Indore", "Bajra mix-up", 2500, commodity="Bajra(Pearl Millet/Cumbu)"),
        "junk",
    ], "soybean")
    assert len(rows) == 2
    assert rows[0]["modal_price"] == 7150.0 and rows[0]["min_price"] == 6900.0 and rows[0]["max_price"] is None
    assert rows[0]["date"] == "2026-12-12" and rows[1]["date"] == "2026-12-11"
    assert lp.parse_records(None) == [] and lp.parse_records({"records": []}) == []


def test_rice_uses_dataset_paddy_name():
    rows = lp.parse_records([rec("Raipur", "Raipur APMC", 2300, commodity="Paddy(Common)"),
                             rec("Raipur", "Old", 2200, commodity="Paddy(Dhan)(Common)")], "rice")
    assert len(rows) == 2


# ── Summary ──────────────────────────────────────────────────────────────────
def mp_rows():
    return lp.parse_records([
        rec("Indore", "Indore APMC", 7000),
        rec("Indore", "Indore APMC", 7200, variety="Black"),   # same market: median 7100
        rec("Indore", "Mhow APMC", 6900),
        rec("Harda", "Harda APMC", 7500),
        rec("Sagar", "Rahatgarh APMC", 7080),
        rec("Rajgarh", "Biaora APMC", 7230),
        rec("Dewas", "Dewas APMC", 6000, day="01/11/2026"),     # stale market, ignored
    ], "soybean")


def test_summarize_district_reference_and_best():
    s = lp.summarize(mp_rows(), "Indore")
    assert s["current"] == {"price": 7000, "as_of": "2026-12-12", "level": "district", "source": "live",
                            "market": None}  # median of 7100 and 6900
    names = [m["market"] for m in s["markets"]]
    assert names[:2] == ["Indore APMC", "Mhow APMC"]           # farmer's district first
    assert names[2:] == ["Harda APMC", "Biaora APMC", "Rahatgarh APMC"]  # then the state's highest
    assert "Dewas APMC" not in names and len(s["markets"]) <= 6
    assert s["markets"][0] == {"market": "Indore APMC", "district": "Indore", "price": 7100, "date": "2026-12-12"}
    assert s["best"] == {"market": "Harda APMC", "district": "Harda", "price": 7500}  # 7.1% above 7000


def test_summarize_state_reference_when_district_has_no_market():
    s = lp.summarize(mp_rows(), "Bhopal")
    assert s["current"]["level"] == "state" and s["current"]["market"] is None
    assert s["current"]["price"] == 7100  # median of 7100, 6900, 7500, 7080, 7230
    assert s["markets"][0]["market"] == "Harda APMC"
    assert s["best"]["market"] == "Harda APMC"  # 7500 >= 7100 * 1.03


def test_summarize_no_best_when_within_margin_and_single_market_name():
    rows = lp.parse_records([rec("Harda", "Harda APMC", 7000), rec("Sagar", "Rahatgarh APMC", 7150)], "soybean")
    s = lp.summarize(rows, "Harda")
    assert s["current"]["market"] == "Harda APMC" and s["current"]["price"] == 7000
    assert s["best"] is None  # 7150 is only 2.1% above
    assert lp.summarize([], "Harda") == {"current": None, "markets": [], "best": None}


def test_summarize_district_aliases_and_split_districts():
    rows = lp.parse_records([rec("Belagavi", "Belgaum APMC", 4500, commodity="Tomato"),
                             rec("Bengaluru South", "Ramanagara APMC", 2000, commodity="Tomato"),
                             rec("Chamarajanagar", "Chamarajanagar APMC", 1700, commodity="Tomato")], "tomato")
    assert lp.summarize(rows, "Belgaum")["current"]["market"] == "Belgaum APMC"
    assert lp.summarize(rows, "Bengaluru")["current"]["market"] == "Ramanagara APMC"


# ── Fetching ─────────────────────────────────────────────────────────────────
def test_fetch_today_needs_key(monkeypatch):
    assert lp.fetch_today("soybean", "Madhya Pradesh") == []  # no key: no network call


def test_fetch_today_request_cache_and_backoff(monkeypatch):
    import requests
    monkeypatch.setenv(lp.ENV_KEY, FAKE_KEY)
    calls = []

    def get(url, params=None, headers=None, timeout=None):
        calls.append(params)
        assert headers["User-Agent"].startswith("FasalClinic") and timeout == lp.TIMEOUT
        return FakeResp({"total": 2, "count": 2, "records": [rec("Indore", "Indore APMC", 7000),
                                                             rec("Harda", "Harda APMC", "7500")]})

    monkeypatch.setattr(requests, "get", get)
    rows = lp.fetch_today("soybean", "Madhya Pradesh")
    assert [r["modal_price"] for r in rows] == [7000.0, 7500.0]
    assert calls[0]["filters[state.keyword]"] == "Madhya Pradesh"
    assert calls[0]["filters[commodity.keyword]"] == "Soyabean" and calls[0]["api-key"] == FAKE_KEY
    assert lp.fetch_today("soybean", "Madhya Pradesh") == rows and len(calls) == 1  # memory cache
    lp._mem.clear()
    assert lp.fetch_today("soybean", "Madhya Pradesh") == rows and len(calls) == 1  # disk cache

    # A failure: logged without the key, then no calls for 10 minutes
    def boom(*a, **kw):
        calls.append("boom")
        raise requests.exceptions.ConnectionError(f"Max retries exceeded with url: /x?api-key={FAKE_KEY}&format=json")

    monkeypatch.setattr(requests, "get", boom)
    assert lp.fetch_today("wheat", "Madhya Pradesh") == []
    assert lp.fetch_today("wheat", "Madhya Pradesh") == [] and calls.count("boom") == 1


def test_fetch_failure_never_logs_key(monkeypatch, caplog):
    import requests
    monkeypatch.setenv(lp.ENV_KEY, FAKE_KEY)

    def boom(*a, **kw):
        raise requests.exceptions.ConnectionError(f"url: /resource?api-key={FAKE_KEY}&format=json")

    monkeypatch.setattr(requests, "get", boom)
    with caplog.at_level("WARNING"):
        assert lp.fetch_today("onion", "Maharashtra") == []
    assert caplog.text and FAKE_KEY not in caplog.text


def test_fetch_tries_alternative_name_and_handles_http_error(monkeypatch):
    import requests
    monkeypatch.setenv(lp.ENV_KEY, FAKE_KEY)
    asked = []

    def get(url, params=None, **kw):
        asked.append(params["filters[commodity.keyword]"])
        if params["filters[commodity.keyword]"] == "Paddy(Common)":
            return FakeResp({"total": 0, "records": []})
        return FakeResp({"total": 1, "records": [rec("Raipur", "Raipur APMC", 2300, commodity="Paddy(Dhan)(Common)")]})

    monkeypatch.setattr(requests, "get", get)
    assert len(lp.fetch_today("rice", "Chhattisgarh")) == 1 and asked == ["Paddy(Common)", "Paddy(Dhan)(Common)"]

    monkeypatch.setattr(requests, "get", lambda *a, **kw: FakeResp({"error": "key"}, status=403))
    assert lp.fetch_today("maize", "Bihar") == []


# ── Overlay in get_market_advice ─────────────────────────────────────────────
def make_series(base=2000.0, last=(2025, 10)):
    rise = {10: 0.95, 11: 0.98, 12: 1.02, 1: 1.05}
    return {f"{y}-{m:02d}": base * rise.get(m, 1.0) for y in range(2018, 2026) for m in range(1, 13) if (y, m) <= last}


def ceda_state_only(path, payload=None, *, offline=False):
    if payload.get("chart_type") == "map":
        return []
    if payload["calculation_type"] == "m":
        return [{"t": t, "p_modal": v} for t, v in make_series().items()]
    return [{"t": "2025-10-30", "p_modal": 1900}]


def live_rows(*prices_by_district):
    return lp.parse_records([rec(d, f"{d} APMC", p, commodity="Potato") for d, p in prices_by_district], "potato")


def test_no_key_behaviour_unchanged(monkeypatch):
    monkeypatch.setattr(md, "ceda_request", ceda_state_only)
    monkeypatch.setattr(lp, "fetch_today", lambda *a, **kw: pytest.fail("live fetch without a key"))
    a = md.get_market_advice("potato", "Chhattisgarh", "Raipur", today=date(2026, 12, 13))
    assert a["current"] == {"price": 1900, "as_of": "2025-10-30", "level": "state", "source": "ceda"}
    assert a["live"] is False and a["markets"] == [] and a["sources"] == [md.CEDA_SOURCE]
    e = md.empty_advice("rice")
    assert e["live"] is False and e["markets"] == []


def test_overlay_live_prices(monkeypatch):
    monkeypatch.setenv(lp.ENV_KEY, FAKE_KEY)
    monkeypatch.setattr(md, "ceda_request", ceda_state_only)
    seen = []

    def fetch(crop, state, **kw):
        seen.append((crop, state))
        return live_rows(("Raipur", 2100), ("Durg", 2300), ("Bilaspur", 2000))

    monkeypatch.setattr(lp, "fetch_today", fetch)
    a = md.get_market_advice("potato", "Chhattisgarh", "Raipur", today=date(2026, 12, 13))
    assert seen == [("potato", "Chhattisgarh")]
    assert a["live"] is True
    assert a["current"] == {"price": 2100, "as_of": "2026-12-12", "level": "district", "source": "live",
                            "market": "Raipur APMC"}
    assert a["data_as_of"] == "2026-12-12"
    assert a["best_mandi"] == {"district": "Durg", "price": 2300, "market": "Durg APMC"}
    assert [m["market"] for m in a["markets"]] == ["Raipur APMC", "Durg APMC", "Bilaspur APMC"]
    assert a["season_band"] and len(a["history"]) == 24  # CEDA history still drives the band
    assert a["sources"] == [md.CEDA_SOURCE, lp.SOURCE]
    assert a["advice"] in {"sell", "wait"}


def test_overlay_without_history_and_msp(monkeypatch):
    monkeypatch.setenv(lp.ENV_KEY, FAKE_KEY)
    monkeypatch.setattr(md, "ceda_request", lambda *a, **kw: None)  # CEDA down, no snapshot
    monkeypatch.setattr(lp, "fetch_today", lambda crop, state, **kw: lp.parse_records(
        [rec("Raipur", "Raipur APMC", 2200, commodity="Paddy(Common)")], "rice"))
    a = md.get_market_advice("rice", "Chhattisgarh", "Raipur", today=date(2026, 12, 13))
    assert a["live"] is True and a["current"]["price"] == 2200
    assert a["advice"] == "sell_at_msp" and a["msp"] == 2369  # below MSP
    assert a["season_band"] == [] and a["history"] == [] and a["sources"] == [lp.SOURCE]
    assert a["best_mandi"] is None

    monkeypatch.setattr(lp, "fetch_today", lambda crop, state, **kw: lp.parse_records(
        [rec("Raipur", "Raipur APMC", 2500, commodity="Paddy(Common)")], "rice"))
    lp.clear_cache()
    assert md.get_market_advice("rice", "Chhattisgarh", "Raipur")["advice"] == "sell"


def test_overlay_failures_fall_back(monkeypatch):
    monkeypatch.setenv(lp.ENV_KEY, FAKE_KEY)
    monkeypatch.setattr(md, "ceda_request", ceda_state_only)
    monkeypatch.setattr(lp, "fetch_today", lambda *a, **kw: [])  # nothing traded / API down
    a = md.get_market_advice("potato", "Chhattisgarh", "Raipur", today=date(2026, 12, 13))
    assert a["live"] is False and a["current"]["source"] == "ceda"

    def broken(*a, **kw):
        raise RuntimeError("bug")

    monkeypatch.setattr(lp, "summarize", broken)
    monkeypatch.setattr(lp, "fetch_today", lambda *a, **kw: live_rows(("Raipur", 2100)))
    b = md.get_market_advice("potato", "Chhattisgarh", "Raipur", today=date(2026, 12, 13))
    assert b["live"] is False and b["current"]["price"] == 1900
    # offline never goes live
    monkeypatch.setattr(lp, "fetch_today", lambda *a, **kw: pytest.fail("live fetch offline"))
    assert md.get_market_advice("potato", "Chhattisgarh", "Raipur", offline=True)["live"] is False


# ── fair_price_verdict ───────────────────────────────────────────────────────
def advice_for(crop="potato", price=2000, level="district", markets=None, best=None):
    a = md.empty_advice(crop, "Chhattisgarh", "Raipur")
    a["current"] = {"price": price, "as_of": "2026-12-12", "level": level, "source": "live", "market": None}
    a["markets"], a["best_mandi"] = markets or [], best
    return a


def test_verdict_fair():
    v = md.fair_price_verdict(advice_for(price=2000), 1950)  # 97.5% of today's price
    assert v["verdict"] == "fair" and v["reference"] == 2000 and v["reference_place"] == "Raipur"
    assert v["gap"] == 50 and v["pct"] == 2 and v["msp"] is None and v["better"] is None
    assert v["price"] == 1950 and v["offer_unit"] == "quintal" and v["as_of"] == "2026-12-12"
    assert md.fair_price_verdict(advice_for(price=2000), 2100)["gap"] == -100  # above today's price


def test_verdict_low_with_better_market():
    markets = [{"market": "Raipur APMC", "district": "Raipur", "price": 2000, "date": "2026-12-12"},
               {"market": "Durg APMC", "district": "Durg", "price": 2200, "date": "2026-12-12"}]
    a = advice_for(price=2000, level="state", markets=markets,
                   best={"district": "Durg", "price": 2200, "market": "Durg APMC"})
    v = md.fair_price_verdict(a, 1800)
    assert v["verdict"] == "low" and v["gap"] == 200 and v["pct"] == 10
    assert v["reference_place"] == "Chhattisgarh"
    assert v["better"] == {"market": "Durg APMC", "district": "Durg", "price": 2200, "gain": 400}
    # a market only Rs 30 above today's price is not "better"
    a2 = advice_for(price=2000, markets=[{"market": "M", "district": "D", "price": 2030, "date": "x"}])
    assert md.fair_price_verdict(a2, 1800)["better"] is None


def test_verdict_below_msp():
    v = md.fair_price_verdict(advice_for("rice", price=2300), 2200)
    assert v["verdict"] == "below_msp" and v["msp"] == 2369 and v["gap"] == 100
    # sugarcane has no MSP: never below_msp
    assert md.fair_price_verdict(advice_for("sugarcane", price=350), 300)["verdict"] == "low"


def test_verdict_kg_conversion():
    v = md.fair_price_verdict(advice_for("tomato", price=1700), 20)  # Rs 20/kg
    assert v["price"] == 2000 and v["offer_unit"] == "kg" and v["verdict"] == "above"
    v = md.fair_price_verdict(advice_for("tomato", price=1700), 12)  # Rs 12/kg = 1200/q
    assert v["price"] == 1200 and v["verdict"] == "low"
    # crashed tomato: Rs 150 is per quintal, not per kg
    v = md.fair_price_verdict(advice_for("tomato", price=300), 150)
    assert v["price"] == 150 and v["offer_unit"] == "quintal"


def test_verdict_no_reference():
    assert md.fair_price_verdict(md.empty_advice("rice"), 2000) is None
    assert md.fair_price_verdict(None, 2000) is None
    assert md.fair_price_verdict(advice_for(), 0) is None
    assert md.fair_price_verdict(advice_for(), "abc") is None


def test_empty_day_and_failure_keep_last_saved_prices(monkeypatch):
    """Never a blank answer: a day with no rows, or an API failure, keeps the last saved prices (any age)."""
    import json
    import time
    import requests
    monkeypatch.setenv(lp.ENV_KEY, FAKE_KEY)
    monkeypatch.setattr(requests, "get", lambda *a, **kw: FakeResp(
        {"total": 1, "count": 1, "records": [rec("Raipur", "Raipur APMC", 2400, commodity="Paddy(Common)", state="Chattisgarh")]}))
    rows = lp.fetch_today("rice", "Chhattisgarh")
    assert rows and rows[0]["modal_price"] == 2400.0
    # Make the saved copy a week old and expired, then the API reports nothing today
    path = lp._cache_path("rice", "Chhattisgarh")
    blob = json.loads(path.read_text(encoding="utf-8"))
    blob["fetched_at"] = time.time() - 7 * 24 * 3600
    path.write_text(json.dumps(blob), encoding="utf-8")
    lp._mem.clear()
    monkeypatch.setattr(requests, "get", lambda *a, **kw: FakeResp({"total": 0, "count": 0, "records": []}))
    assert lp.fetch_today("rice", "Chhattisgarh") == rows
    assert json.loads(path.read_text(encoding="utf-8"))["rows"] == rows  # not overwritten with nothing
    lp._mem.clear()

    def boom(*a, **kw):
        raise requests.exceptions.ConnectionError("down")

    monkeypatch.setattr(requests, "get", boom)
    assert lp.fetch_today("rice", "Chhattisgarh") == rows


def test_state_spellings():
    assert lp.state_names("Chhattisgarh")[0] == "Chattisgarh"
    assert lp.state_names("Kerala")[0] == "Keralam"
    assert lp.state_names("Jammu & Kashmir") == ["Jammu and Kashmir"]
    assert lp.state_names("Karnataka") == ["Karnataka"]


def test_verdict_above_market_and_fair_band():
    assert md.fair_price_verdict(advice_for("tomato", price=1700), 10000)["verdict"] == "above"
    assert md.fair_price_verdict(advice_for("tomato", price=1700), 1800)["verdict"] == "fair"


def test_lowball_offer_is_not_read_as_per_kg():
    v = md.fair_price_verdict(advice_for("tomato", price=2430), 50)
    assert v["offer_unit"] == "quintal" and v["verdict"] == "low"
