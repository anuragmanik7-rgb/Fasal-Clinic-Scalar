"""
Build data/market/snapshot.json: the offline copy of CEDA mandi prices.

For every crop in utils.market_data.CROP_COMMODITIES and every state in
utils.locations.INDIAN_LOCATIONS it stores the monthly state-level modal price
from 2017 to the latest month, plus the latest daily modal and its date.
Requests go one at a time with a pause, through the 7-day disk cache, so a
re-run is cheap. Imported CSV data already in the snapshot (districts, and
state months newer than CEDA's) is kept.

    .venv/Scripts/python scripts/build_market_snapshot.py [--states Chhattisgarh,Punjab] [--crops rice,wheat]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from utils import market_data as md  # noqa: E402
from utils.locations import INDIAN_LOCATIONS  # noqa: E402


def _keep_import(old: dict | None, series: dict[str, float], latest: dict | None) -> tuple[dict, dict | None, str]:
    """Carry over imported months newer than CEDA's last month, and a newer imported latest price."""
    if not old or old.get("source") != "import":
        return series, latest, "ceda"
    last = max(series) if series else ""
    extra = {t: v for t, v in md.decode_series(old).items() if t > last}
    old_latest = old.get("latest") or {}
    if old_latest.get("date") and (not latest or old_latest["date"] > latest["date"]):
        return {**series, **extra}, old_latest, "import"
    return {**series, **extra}, latest, "ceda"


def _fetch(*args, pause: float) -> list | None:
    """One polite request (cache first); one retry after a failure. Skips the runtime circuit breaker."""
    for attempt in range(2):
        md._down_until = 0.0
        rows = md.fetch_prices(*args)
        time.sleep(pause)
        if rows is not None:
            return rows
        time.sleep(5)
    return None


def build(states: list[str], crops: list[str], pause: float, today: date) -> dict:
    old = md.load_snapshot()
    start, end = f"{today.year - md.HISTORY_YEARS}-01-01", f"{today.year}-12-31"
    series_out: dict[str, dict] = {}
    n_req = n_series = 0
    for state in states:
        sid = md.STATE_IDS.get(state)
        if sid is None:
            print(f"skip {state}: no census state id")
            continue
        for crop in crops:
            cid = md.CROP_COMMODITIES[crop]["id"]
            rows = _fetch(sid, cid, start, end, "m", pause=pause)
            n_req += 1
            series = md.monthly_series(rows)
            latest = None
            if series:
                s, e = md._window(max(series))
                latest = md.latest_daily(_fetch(sid, cid, s, e, "d", pause=pause))
                n_req += 1
            old_entry = ((old.get("series") or {}).get(state) or {}).get(crop)
            series, latest, source = _keep_import(old_entry, series, latest)
            if not series:
                print(f"  {state:15s} {crop:10s} no data")
                continue
            entry = md.encode_series(series)
            entry["latest"] = ({"date": latest["date"], "modal": int(round(float(latest["modal"])))}
                               if latest else None)
            entry["source"] = source
            series_out.setdefault(state, {})[crop] = entry
            n_series += 1
            print(f"  {state:15s} {crop:10s} {entry['start']}..{max(series)} "
                  f"({len(series)} months) latest={entry['latest']}", flush=True)
    return {
        "version": 1,
        "built_at": datetime.now().isoformat(timespec="seconds"),
        "unit": "Rs/quintal",
        "note": "Monthly state-level modal prices (latest = latest daily modal). "
                "Source: CEDA Agri Market Data (Ashoka University), from AGMARKNET.",
        "sources": [md.CEDA_SOURCE],
        "series": series_out,
        "districts": old.get("districts") or {},
        "imports": old.get("imports") or [],
        "_stats": {"requests": n_req, "series": n_series},
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--states", help="comma-separated (default: all in utils/locations.py)")
    parser.add_argument("--crops", help="comma-separated (default: all mapped crops)")
    parser.add_argument("--pause", type=float, default=0.5, help="seconds between requests")
    parser.add_argument("--out", default=str(md.SNAPSHOT_PATH))
    args = parser.parse_args(argv)

    states = [s.strip() for s in args.states.split(",")] if args.states else list(INDIAN_LOCATIONS)
    crops = [c.strip() for c in args.crops.split(",")] if args.crops else list(md.CROP_COMMODITIES)
    unknown = [c for c in crops if c not in md.CROP_COMMODITIES]
    if unknown:
        parser.error(f"unknown crops: {unknown}")

    t0 = time.time()
    snap = build(states, crops, args.pause, date.today())
    stats = snap.pop("_stats")
    if not stats["series"]:
        sys.exit("No data fetched (is CEDA reachable?); snapshot left unchanged.")
    if args.states or args.crops:  # partial run: merge into the existing snapshot
        old = md.load_snapshot()
        merged = dict(old.get("series") or {})
        for state, crops_map in snap["series"].items():
            merged[state] = {**(merged.get(state) or {}), **crops_map}
        snap["series"] = merged
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snap, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {out} ({out.stat().st_size / 1024:.0f} KB): {stats['series']} series, "
          f"{stats['requests']} requests in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
