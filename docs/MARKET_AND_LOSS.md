# Fasal Clinic: "Sell or wait" market advisor and crop-loss record

This is the design contract for the problem statement "Farmer income protection, market access and digital crop-loss
assessment". The backend and the frontend both build against this file.

## 1. Data sources

| Source | What we use | Access |
|---|---|---|
| **CEDA Agri Market Data** (Ashoka University, from AGMARKNET) | Monthly and daily min/max/modal prices per state and district, 2000 to the latest month (Oct 2025 when this was written) | The chart API used by agmarknet.ceda.ashoka.edu.in: `GET /api/states`, `GET /api/commodities`, `POST /api/prices` with `{state_id, commodity_id, district_id, calculation_type: "d"\|"m", start_date, end_date}`. Bulk CSV needs a free email sign-in (one-time code). |
| **AIKosh: Variety-wise Daily Market Prices** (AGMARKNET, Open Government License) | Variety-level daily prices | Download needs an AIKosh sign-in. We support it through the **CSV importer**. |
| **AIKosh: CROPIC dataset** (DA&FW, restricted) | Shapes our crop-loss record so it lines up with PMFBY's CROPIC photo verification | Restricted. We mirror its purpose (geo-tagged photo plus crop health plus cause) and do not use its rows. |
| MSP table (already in `agents/knowledge_agent.py`) | Floor price for MSP crops | Static |

Be polite to CEDA:
- Cache every response on disk (`data/market/cache/`, 7-day TTL).
- Ship an offline snapshot (`data/market/snapshot.json`).
- Send a clear User-Agent, and never fetch inside a tight loop.
- Credit CEDA and AGMARKNET wherever prices are shown.

## 2. "Sell or wait" logic (`utils/market_data.py`)

1. **Map the crop** to a CEDA commodity: rice → Paddy(Dhan)(Common); wheat, maize, tomato, potato, onion, cotton, soybean, groundnut, ragi, sugarcane where present. Unknown crops give `advice: "no_data"`.
2. **History:** monthly modal prices for the farmer's state (and district when CEDA has it) over the last 8 years.
3. **Seasonal band:** for each calendar month, the p25, median and p75 of `modal / that year's mean`. Removing each year's level keeps inflation out of the pattern.
4. **Current price:** the latest daily modal (district if available, else state), with its date. This replaces the random price in `knowledge_agent._get_market_price`. Keep `msp`, and set `source`.
5. **Outlook:** the typical change from this month to each of the next 1–3 months (median over the years). `best_month` is the month in the next 3 with the highest typical change.
6. **Advice** (first rule that matches):
   - `sell_at_msp`: an MSP crop whose mandi price is below the MSP.
   - `sell_soon`: a perishable crop (tomato, onion when fresh, leafy vegetables), with no wait advice.
   - `wait`: a typical rise of at least 6% within 3 months, and the current price at or below the seasonal median. Set `wait_weeks`.
   - `sell`: the current price at or above the seasonal p75, or a typical fall ahead.
   - Otherwise `sell` with a neutral reason.
7. **Best mandi:** the district in the same state with the highest modal price last month, shown only when it beats the farmer's district by at least 3%.

## 3. Crop-loss record (`utils/crop_loss.py`)

- Built when a photo was sent. With text only, `loss_record` is null.
- **Location:** photo EXIF GPS first, then device GPS sent by the page (`lat`, `lon`, `accuracy`), then the district centre. Record which one was used.
- **Season:** kharif (Jun–Oct), rabi (Nov–Mar) or zaid (Apr–May), from the date.
- **Damage estimate:** only for a confident disease or pest diagnosis. It's a range around `100 − health_before` (from `_calculate_health_trajectory`), ±7, clamped to 0–100.
- **Outputs:**
  - an evidence PDF (photo thumbnail, every field, the disclaimer)
  - a CROPIC-style JSON, both in `models/outputs/`
- `report_by` = the time of capture + 72 hours: PMFBY's window for reporting localized damage. The helpline is **14447**.

## 4. API contract (additions to `POST /api/diagnose`)

**Extra request fields (all optional):** `lat`, `lon`, `accuracy` (device GPS, sent only when the farmer turned on "Add my location").

**`stage` knowledge `done` `data`** gains `"market": {"advice", "price", "change_pct"}`.

**`result.data`** gains:

```json
"market_advice": {
  "crop": "rice", "commodity": "Paddy(Dhan)(Common)", "state": "Chhattisgarh", "district": "Raipur", "unit": "quintal",
  "current": {"price": 1917, "as_of": "2025-10-30", "level": "district|state", "source": "ceda|import"},
  "msp": 2369,
  "history": [{"month": "2023-11", "modal": 1890}],
  "season_band": [{"month": 1, "p25": 0.97, "median": 1.0, "p75": 1.04}],
  "usual_now": 1880,
  "outlook": {"best_month": 2, "typical_change_pct": 6.2},
  "advice": "sell|wait|sell_at_msp|sell_soon|no_data",
  "wait_weeks": 6,
  "reasons": [{"key": "reason_rise_ahead", "vars": {"pct": "6", "month": "2"}}],
  "best_mandi": {"district": "Durg", "price": 1960},
  "data_as_of": "2025-10-30",
  "sources": [{"name": "CEDA Agri Market Data (Ashoka University), from AGMARKNET", "url": "https://agmarknet.ceda.ashoka.edu.in"}]
},
"loss_record": {
  "record_id": "FC-20261027-8F3A2C", "created_at": "ISO",
  "location": {"lat": 21.25, "lon": 81.63, "source": "photo|device|district", "accuracy_m": 30},
  "state": "Chhattisgarh", "district": "Raipur", "crop": "rice", "season": "kharif",
  "cause": {"type": "disease|pest|weather|unknown", "name": "localized name"},
  "damage_pct": {"low": 20, "high": 34},
  "ai_confidence": 0.87,
  "photo": {"sha256": "…", "taken_at": "ISO|null", "width": 1280, "height": 960},
  "report_by": "ISO",
  "helpline": "14447",
  "evidence_pdf_url": "/files/claim_FC-….pdf",
  "cropic_json_url": "/files/claim_FC-….json"
}
```

Month numbers are 1–12; the page formats them in the farmer's language. `GET /api/market?crop=&state=&district=` returns `market_advice` alone, so the page can show it before a diagnosis.

## 5. New strings (`utils/i18n.py`, all 11 languages)

`market_title` Sell or wait · `advice_sell` Sell now · `advice_wait` Wait about {weeks} weeks ·
`advice_sell_at_msp` Sell at the government procurement centre · `advice_sell_soon` Sell soon, this crop does not keep ·
`advice_no_data` No recent mandi prices for this crop here · `reason_above_usual` Today's price is {pct}% above the usual
for {month}. · `reason_below_usual` Today's price is {pct}% below the usual for {month}. · `reason_rise_ahead` Prices here
usually rise about {pct}% by {month}. · `reason_fall_ahead` Prices here usually fall about {pct}% by {month}. ·
`reason_below_msp` The mandi price is below the MSP of ₹{msp}. · `price_now` Price now · `price_usual` Usual for this
month · `best_mandi` Better price in {district}: ₹{price} · `chart_label` Mandi price, last 2 years · `chart_band` Usual
range · `msp_line` MSP · `data_note` Mandi prices up to {date}, from CEDA (Ashoka University) and AGMARKNET ·
`loss_title` Crop loss record · `loss_lead` Keep this as evidence if you claim crop insurance (PMFBY). ·
`loss_record_id` Record number · `loss_when` Photo taken · `loss_where` Location · `loss_where_photo` from photo ·
`loss_where_device` from your phone · `loss_where_district` district centre (approximate) · `loss_cause` Cause ·
`loss_damage` Estimated damage · `loss_report_by` Report by · `loss_report_note` Tell your insurer within 72 hours of the
damage. · `loss_download` Download claim evidence (PDF) · `loss_call` Call crop insurance helpline 14447 ·
`loss_disclaimer` This is an AI estimate, not an official loss assessment. · `loss_add_location` Add my location to the
loss record · `month_1` … `month_12` January … December (in each language).

## 6. UI (slip)

- **Sell or wait** replaces today's "Mandi price" block:
  - the verdict in the display face, then the reasons
  - price now and the usual for this month (tabular numbers)
  - a 24-month line chart with the usual-range band and a dashed MSP line, following the dataviz skill and colour tokens from `src/index.css`
  - the best-mandi line
  - a small source and date note
- **Crop loss record:** shown when `loss_record` is present.
  - a ruled table of the fields
  - "Report by", with the 72-hour note
  - buttons: download the evidence PDF, call 14447
  - the disclaimer
- **Form:** an "Add my location to the loss record" switch next to the photo, on by default once the farmer has used "Use my location". It sends `lat`, `lon` and `accuracy`.
- **Farm figure:** during knowledge, the mandi beam balance tips toward "wait" or "sell" from `data.market.advice`.
