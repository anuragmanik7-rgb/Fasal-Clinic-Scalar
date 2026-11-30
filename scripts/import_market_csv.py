"""
Merge official AGMARKNET price downloads into data/market/snapshot.json.

Accepted files (columns are detected from the header, any order or case):
  - AIKosh "Variety-wise Daily Market Prices": State, District, Market, Commodity,
    Variety, Grade, Arrival_Date, Min_Price, Max_Price, Modal_Price
  - data.gov.in AGMARKNET daily prices: the same names, sometimes written
    Min_x0020_Price / Modal_x0020_Price, or "Modal Price (Rs./Quintal)"
  - CEDA bulk CSV: state/district/commodity/date with min/max/modal price
    columns (state_name, cmdty, t, p_modal and similar spellings)

Rows are aggregated to the mean modal price per month, per state (and per
district when the file has one that is in utils/locations.py). Imported months
replace the same months in the snapshot; a newer latest daily price becomes the
series' current price with source "import".

    .venv/Scripts/python scripts/import_market_csv.py FILE.csv [MORE.csv ...] [--dry-run]
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from utils import market_data as md  # noqa: E402
from utils.locations import INDIAN_LOCATIONS  # noqa: E402

FIELDS = ("state", "district", "market", "commodity", "variety", "date", "min", "max", "modal")
_EXACT = {
    "state": {"state", "statename", "stname"},
    "district": {"district", "districtname", "distname"},
    "market": {"market", "marketname", "apmc", "mandi", "mandiname"},
    "commodity": {"commodity", "commodityname", "cmdty", "commoditydispname", "crop"},
    "variety": {"variety", "varietyname"},
    "date": {"arrivaldate", "date", "pricedate", "reporteddate", "t", "tradedate", "arrival"},
    "min": {"minprice", "pmin", "minimumprice", "min"},
    "max": {"maxprice", "pmax", "maximumprice", "max"},
    "modal": {"modalprice", "pmodal", "modal"},
}
_PREFIX = {"min": ("minprice", "minimumprice"), "max": ("maxprice", "maximumprice"), "modal": ("modalprice",)}
DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d-%b-%Y", "%d %b %Y", "%d-%B-%Y",
                "%Y/%m/%d", "%m/%d/%Y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m")


def _norm_header(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.replace("_x0020_", "_").lower())


def detect_columns(headers: list[str]) -> dict[str, str]:
    """{field: header} for the fields we use; needs at least state, commodity, date and modal."""
    found: dict[str, str] = {}
    norms = [(h, _norm_header(h)) for h in headers]
    for field in FIELDS:
        for h, n in norms:
            if n in _EXACT[field] or any(n.startswith(p) for p in _PREFIX.get(field, ())):
                found.setdefault(field, h)
    missing = [f for f in ("state", "commodity", "date", "modal") if f not in found]
    if missing:
        raise ValueError(f"cannot find columns {missing} in header {headers}")
    return found


def parse_date(value: str) -> str | None:
    """ISO date (YYYY-MM-DD, or YYYY-MM for monthly rows)."""
    v = (value or "").strip()
    for fmt in DATE_FORMATS:
        try:
            d = datetime.strptime(v[:19] if "T" in v or len(v) > 10 else v, fmt)
        except ValueError:
            continue
        return d.strftime("%Y-%m") if fmt == "%Y-%m" else d.strftime("%Y-%m-%d")
    return None


_COMMODITY_KEYS = {md._norm(c["name"]): crop for crop, c in md.CROP_COMMODITIES.items()}
_COMMODITY_KEYS.update({"paddydhancommon": "rice", "paddycommon": "rice", "soybean": "soybean",
                        "ragifingermillet": "ragi", "cottonkapas": "cotton"})
_REVERSE_DISTRICTS = {md._norm(census): ours for ours, census in md.DISTRICT_ALIASES.items()}


def map_commodity(name: str) -> str | None:
    return _COMMODITY_KEYS.get(md._norm(name))


def map_district(state: str, name: str) -> str | None:
    key = md._norm(name)
    for d in INDIAN_LOCATIONS.get(state, []):
        if md._norm(d) == key:
            return d
    ours = _REVERSE_DISTRICTS.get(key)
    return ours if ours in INDIAN_LOCATIONS.get(state, []) else None


def _price(value: str) -> float | None:
    try:
        f = float(str(value).replace(",", "").strip())
    except ValueError:
        return None
    return f if f > 0 else None


def read_rows(path: Path) -> tuple[dict[str, str], list[dict[str, str]]]:
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig", errors="replace")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    cols = detect_columns(reader.fieldnames or [])
    return cols, list(reader)


def aggregate(cols: dict[str, str], rows: list[dict[str, str]]) -> tuple[dict, dict, int]:
    """Monthly means and the latest daily mean per (state, crop) and (state, district, crop)."""
    acc: dict[tuple, dict] = defaultdict(lambda: {"months": defaultdict(list), "days": defaultdict(list)})
    used = 0
    for row in rows:
        state = md.match_state(row.get(cols["state"]))
        crop = map_commodity(row.get(cols["commodity"]) or "")
        when = parse_date(row.get(cols["date"]) or "")
        modal = _price(row.get(cols["modal"]) or "")
        if not (state and crop and when and modal):
            continue
        used += 1
        keys = [(state, None, crop)]
        district = map_district(state, row.get(cols["district"]) or "") if "district" in cols else None
        if district:
            keys.append((state, district, crop))
        for key in keys:
            acc[key]["months"][when[:7]].append(modal)
            if len(when) == 10:
                acc[key]["days"][when].append(modal)
    states: dict = {}
    districts: dict = {}
    for (state, district, crop), a in acc.items():
        series = {t: sum(v) / len(v) for t, v in a["months"].items()}
        latest = None
        if a["days"]:
            day = max(a["days"])
            latest = {"date": day, "modal": int(round(sum(a["days"][day]) / len(a["days"][day])))}
        item = {"series": series, "latest": latest}
        if district:
            districts.setdefault(state, {}).setdefault(district, {})[crop] = item
        else:
            states.setdefault(state, {})[crop] = item
    return states, districts, used


def merge_entry(old: dict | None, series: dict[str, float], latest: dict | None) -> dict:
    """Imported months replace the same months; a newer imported latest price becomes current."""
    merged = {**md.decode_series(old), **series}
    entry = md.encode_series(merged)
    old_latest = (old or {}).get("latest")
    if latest and (not old_latest or latest["date"] > str(old_latest.get("date") or "")):
        entry["latest"], entry["source"] = latest, "import"
    else:
        entry["latest"], entry["source"] = old_latest, (old or {}).get("source") or "import"
    return entry


def import_files(paths: list[Path], snapshot_path: Path = md.SNAPSHOT_PATH, dry_run: bool = False) -> dict:
    try:
        snap = json.loads(snapshot_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        snap = {"version": 1, "unit": "Rs/quintal", "sources": [md.CEDA_SOURCE], "series": {}}
    snap.setdefault("series", {})
    snap.setdefault("districts", {})
    snap.setdefault("imports", [])
    report = []
    for path in paths:
        cols, rows = read_rows(path)
        states, districts, used = aggregate(cols, rows)
        for state, crops in states.items():
            for crop, item in crops.items():
                old = snap["series"].setdefault(state, {}).get(crop)
                snap["series"][state][crop] = merge_entry(old, item["series"], item["latest"])
        for state, dmap in districts.items():
            for district, crops in dmap.items():
                for crop, item in crops.items():
                    slot = snap["districts"].setdefault(state, {}).setdefault(district, {})
                    slot[crop] = merge_entry(slot.get(crop), item["series"], item["latest"])
        info = {"file": path.name, "rows": len(rows), "used": used, "columns": cols,
                "series": sorted(f"{s}/{c}" for s, cs in states.items() for c in cs),
                "district_series": sum(len(cs) for d in districts.values() for cs in d.values()),
                "at": datetime.now().isoformat(timespec="seconds")}
        report.append(info)
        snap["imports"].append({k: info[k] for k in ("file", "rows", "used", "at")})
    if IMPORT_SOURCE_NAME not in {s.get("name") for s in snap.get("sources") or []}:
        snap.setdefault("sources", []).append(md.IMPORT_SOURCE)
    if not dry_run:
        snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        snapshot_path.write_text(json.dumps(snap, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return {"snapshot": str(snapshot_path), "files": report, "written": not dry_run}


IMPORT_SOURCE_NAME = md.IMPORT_SOURCE["name"]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--snapshot", type=Path, default=md.SNAPSHOT_PATH)
    parser.add_argument("--dry-run", action="store_true", help="detect and aggregate, don't write")
    args = parser.parse_args(argv)
    result = import_files(args.files, args.snapshot, args.dry_run)
    for f in result["files"]:
        print(f"{f['file']}: {f['used']}/{f['rows']} rows used; columns {f['columns']}")
        print(f"  state series: {', '.join(f['series']) or 'none'}; district series: {f['district_series']}")
    print(("Merged into " if result["written"] else "Dry run, not written: ") + result["snapshot"])


if __name__ == "__main__":
    main()
