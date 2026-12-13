# Fasal Clinic web API

The backend is `web/server.py` (FastAPI). Start it with `python main.py` from the project root. It serves on `http://127.0.0.1:$PORT/`, where `PORT` defaults to 8000. `python main.py --classic` runs only the old Gradio UI.

| Path | What |
|---|---|
| `GET /` | `web/static/index.html` (`Cache-Control: no-store`), or a placeholder page linking to `/classic/` |
| `GET /static/*` | any other files in `web/static/` |
| `GET /classic/` | classic Gradio UI (`/classic` redirects to it) |
| `GET /api/docs` | auto-generated OpenAPI page |

Conventions:
- All JSON is UTF-8. Missing values are `null`; keys are never omitted unless noted.
- `/api/locate`, `/api/transcribe` and `/api/followup` report problems as **200** with an `error` code.
- `/api/meta` and `/api/helpline` return **503** `{"error", "message"}` only if their backing module is missing.

All examples below are copied from real runs, unless marked *illustrative*.

---

## 1. `POST /api/diagnose` (live NDJSON stream)

Multipart form fields:

| Field | Type | Notes |
|---|---|---|
| `image` | file, optional | JPG/PNG/etc, max 20 MB. An empty file part counts as no image. EXIF rotation is applied. |
| `text` | string | Farmer's description. Can be empty when an image is sent. |
| `lang` | string | Language code from `/api/meta` (`en`, `hi`, `hne`, ...). Passed straight to the agents. |
| `state` | string | Farm state (a name from `/api/meta` `states`). Used for mandi prices and the crop-loss record. |
| `district` | string | Used to look up coordinates (`utils.locations.get_coords`) for weather, for district mandi prices, and as the loss record's fallback location. |
| `offline` | `"true"` / `"false"` | Uses cached data and offline models. Mandi prices then come from the disk cache or `data/market/snapshot.json`. |
| `lat`, `lon`, `accuracy` | numbers, optional | Device GPS (accuracy in metres), sent only when the farmer turned on "Add my location". Used only for the crop-loss record. Invalid or `0,0` values are ignored. |

The raw upload bytes are passed to the pipeline as well as the decoded image, so the photo's EXIF GPS and capture time reach the crop-loss record.

The response is `application/x-ndjson; charset=utf-8`: one JSON object per line, flushed as each agent finishes. The whole run has a 180 s limit.

### Events, in order

1. `{"type":"start","stages":["orchestrator","vision","knowledge","compliance","output"],"has_image":bool}`
2. One `{"type":"stage","stage":<name>,"state":"done","t":<s since start>,"data":{...}}` per agent, in pipeline order.
   - Without an image, `{"type":"stage","stage":"vision","state":"skipped","t":...}` (no `data`) follows the orchestrator event right away.
3. Exactly one terminal event:
   - `{"type":"result","data":{...}}`, or
   - `{"type":"error","code":"timeout"|"failed"|"bad_image","message":"..."}`.
   - `bad_image` means the upload could not be decoded or is over 20 MB. It comes right after `start`.

If the stream closes without a terminal event (for example, the network dropped), treat it as `failed`.

### `data` on each stage `done` event

| stage | data |
|---|---|
| orchestrator | `{"route": "vision_first"\|"knowledge_first", "lang", "intent", "crop"}`. `lang` is the language actually used (the orchestrator may auto-detect it). `intent` is free-form. `crop` is the crop named in the text, or `null`. |
| vision | `{"label", "name", "confidence", "source", "uncertain", "invalid_image"}`. `name` is the localized disease name. |
| knowledge | `{"temp_c", "rain_mm", "market": {"advice", "price", "change_pct"}}`. `market` summarises `result.data.market_advice` (below) for the farm figure: `advice` is `"sell"\|"wait"\|"sell_at_msp"\|"sell_soon"\|"no_data"` (`no_data` when nothing is priced), `price` is the current mandi price (Rs/quintal), `change_pct` is `outlook.typical_change_pct`. `alerts` is `{"high": n, "medium": n}`, the weather risk alerts in `result.data.weather_advice` (zeros when there is none). Real (rice, Raipur): `{"temp_c": 29.0, "rain_mm": 0.0, "market": {"advice": "sell_at_msp", "price": 1999.0, "change_pct": 0.4}, "alerts": {"high": 2, "medium": 1}}`. |
| compliance | `{"allowed": bool, "violations": <count>, "risk_level": "low"\|"medium"\|"high"}` |
| output | `{}` |

### Real stream: text-only, Hindi (`text="My tomato leaves have brown spots with yellow rings"`, district Raipur)
```
{"type": "start", "stages": ["orchestrator", "vision", "knowledge", "compliance", "output"], "has_image": false}
{"type": "stage", "stage": "orchestrator", "state": "done", "t": 0.02, "data": {"route": "knowledge_first", "lang": "hi", "intent": "disease", "crop": "tomato"}}
{"type": "stage", "stage": "vision", "state": "skipped", "t": 0.02}
{"type": "stage", "stage": "knowledge", "state": "done", "t": 2.89, "data": {"temp_c": 24.2, "rain_mm": 0.0}}
{"type": "stage", "stage": "compliance", "state": "done", "t": 2.89, "data": {"allowed": true, "violations": 0, "risk_level": "low"}}
{"type": "stage", "stage": "output", "state": "done", "t": 7.02, "data": {}}
{"type": "result", "data": {"status": "output_complete", "lang": "hi", "elapsed": 7.02, "has_image": false, "diagnosis": {"label": "unknown", "name": "अज्ञात - फसल फोटो अपलोड करें", "confidence": 0.0, "source": null, "uncertain": true, "invalid_image": false, "top3": []}, "crop": "tomato", "severity": null, "yield_loss": null, "treatment": null, "recommendations": ["बारिश की संभावना: कवकनाशी छिड़काव में देरी करें। खेत की निकासी सुनिश्चित करें।"], "compliance": {...}, "weather": {...}, "market": null, "health": {"before": 50.0, "after": 50.0}, "final_response": "⚠️ फसल की बीमारी स्पष्ट रूप से पहचान नहीं हो पाई। ...", "audio_url": "/files/response_hi_204555.mp3", "pdf_url": "/files/audit_20261026_204559.pdf"}}
```

### Real stream: with an image (English, a synthetic leaf photo, so the result is uncertain)
```
{"type": "start", "stages": ["orchestrator", "vision", "knowledge", "compliance", "output"], "has_image": true}
{"type": "stage", "stage": "orchestrator", "state": "done", "t": 0.0, "data": {"route": "vision_first", "lang": "en", "intent": "disease_detection", "crop": "tomato"}}
{"type": "stage", "stage": "vision", "state": "done", "t": 13.11, "data": {"label": "uncertain_detection", "name": "Uncertain - Need clearer photo", "confidence": 0.1133, "source": "vit", "uncertain": true, "invalid_image": false}}
{"type": "stage", "stage": "knowledge", "state": "done", "t": 14.23, "data": {"temp_c": 24.2, "rain_mm": 0.0}}
{"type": "stage", "stage": "compliance", "state": "done", "t": 14.23, "data": {"allowed": true, "violations": 0, "risk_level": "low"}}
{"type": "stage", "stage": "output", "state": "done", "t": 17.81, "data": {}}
{"type": "result", "data": { ...full result below... }}
```

### Real stream: with a photo carrying EXIF GPS (Chhattisgarhi, Raipur, `text="धान के पाना म भूरा दाग"`)
The photo was a generated JPEG, so the image validator rejected it; `crop` and the market advice come from the rice named in the text, and the loss record is still made because a photo was sent. `t` values are left out.
```
{"type": "start", "stages": ["orchestrator", "vision", "knowledge", "compliance", "output"], "has_image": true}
{"type": "stage", "stage": "orchestrator", "state": "done", "data": {"route": "vision_first", "lang": "hne", "intent": "disease_detection", "crop": "rice"}}
{"type": "stage", "stage": "vision", "state": "done", "data": {"label": "invalid_image", "name": "Invalid Image", "confidence": 0.0, "source": "image_validator", "uncertain": false, "invalid_image": true}}
{"type": "stage", "stage": "knowledge", "state": "done", "data": {"temp_c": 27.0, "rain_mm": 0.0, "market": {"advice": "sell_at_msp", "price": 1999.0, "change_pct": 0.4}}}
{"type": "stage", "stage": "compliance", "state": "done", "data": {"allowed": true, "violations": 0, "risk_level": "low"}}
{"type": "stage", "stage": "output", "state": "done", "data": {}}
{"type": "result", "data": {"...": "...", "crop": "rice", "market": null, "market_advice": {...}, "loss_record": {...}}}
```
`market_advice` and `loss_record` from this run are shown in full under "Result `data`" below.

Other real events:
```
{"type": "stage", "stage": "vision", "state": "done", "t": 0.11, "data": {"label": "invalid_image", "name": "Invalid Image", "confidence": 0.0, "source": "image_validator", "uncertain": false, "invalid_image": true}}
{"type": "stage", "stage": "compliance", "state": "done", "t": 0.58, "data": {"allowed": false, "violations": 1, "risk_level": "high"}}
{"type": "error", "code": "failed", "message": "sequence item 0: expected str instance, dict found"}
```
The last two lines come from "Can I spray endosulfan on my cotton?". The pipeline crashes in the output agent: see Known issues.

### Result `data` (real, from the image run above)
```json
{
  "status": "output_complete",
  "lang": "en",
  "elapsed": 17.81,
  "has_image": true,
  "diagnosis": {
    "label": "uncertain_detection",
    "name": "Uncertain - Need clearer photo",
    "confidence": 0.1133,
    "source": "vit",
    "uncertain": true,
    "invalid_image": false,
    "top3": []
  },
  "crop": "tomato",
  "severity": null,
  "yield_loss": null,
  "treatment": "Consult your nearest Krishi Vigyan Kendra (KVK) for expert advice. Helpline: 1800-180-1551",
  "recommendations": ["Rain expected: Delay fungicide spray. Ensure field drainage."],
  "compliance": {
    "allowed": true,
    "risk_level": "low",
    "violations": [],
    "disclaimers": [
      "Validate all recommendations with your local Krishi Vigyan Kendra (KVK).",
      "Follow Integrated Pest Management (IPM) practices.",
      "Wear protective equipment when handling agrochemicals.",
      "Observe pre-harvest interval (PHI) before crop harvesting.",
      "This is AI-generated advice. Consult agricultural officer for critical decisions.",
      "Helpline: 1800-180-1551 (Kisan Call Center, Toll-Free)"
    ],
    "alternatives": []
  },
  "weather": {"temp_c": 24.2, "rain_mm": 0.0, "humidity": 68.0, "wind_speed": 10.1, "desc": null, "source": "open-meteo"},
  "market": null,
  "health": {"before": 50.0, "after": 54.0},
  "final_response": "⚠️ Could not identify crop disease clearly.\n\n📸 Tips for better photo:\n• Use good lighting\n• Take close-up of affected leaf\n• Avoid shadows and blur\n• Show both healthy and diseased parts\n\nPlease upload a clearer photo of the affected crop leaf.",
  "audio_url": "/files/response_en_204737.mp3",
  "pdf_url": "/files/audit_20261026_204740.pdf"
}
```

The result now also carries `market_advice` and `loss_record` (that run predates them). Real values, from the Chhattisgarhi photo run above (`history` and `season_band` shortened; the run returned 24 and 12 entries):
```json
"market_advice": {
  "crop": "rice", "commodity": "Paddy(Dhan)(Common)", "state": "Chhattisgarh", "district": "Raipur", "unit": "quintal",
  "current": {"price": 1999, "as_of": "2025-10-30", "level": "district", "source": "ceda"},
  "msp": 2369,
  "history": [{"month": "2023-11", "modal": 2060}, {"month": "2023-12", "modal": 2238}, {"month": "2024-01", "modal": 2172},
              "...", {"month": "2025-08", "modal": 1981}, {"month": "2025-09", "modal": 1977}, {"month": "2025-10", "modal": 2013}],
  "season_band": [{"month": 1, "p25": 0.968, "median": 0.99, "p75": 1.033}, {"month": 2, "p25": 0.988, "median": 1.007, "p75": 1.029},
                  "...", {"month": 11, "p25": 0.997, "median": 1.018, "p75": 1.033}, {"month": 12, "p25": 0.996, "median": 1.003, "p75": 1.03}],
  "usual_now": 2127,
  "outlook": {"best_month": 12, "typical_change_pct": 0.4,
              "changes": [{"month": 11, "months_ahead": 1, "change_pct": -0.9}, {"month": 12, "months_ahead": 2, "change_pct": 0.4},
                          {"month": 1, "months_ahead": 3, "change_pct": 0.4}]},
  "advice": "sell_at_msp",
  "wait_weeks": null,
  "reasons": [{"key": "reason_below_msp", "vars": {"msp": "2369"}}],
  "best_mandi": {"district": "Surguja", "price": 2275},
  "data_as_of": "2025-10-30",
  "sources": [{"name": "CEDA Agri Market Data (Ashoka University), from AGMARKNET", "url": "https://agmarknet.ceda.ashoka.edu.in"}]
},
"loss_record": {
  "record_id": "FC-20261027-8D7F7F", "created_at": "2026-10-27T10:16:56+05:30",
  "location": {"lat": 21.241667, "lon": 81.6375, "accuracy_m": 8.0, "source": "photo"},
  "state": "Chhattisgarh", "district": "Raipur", "crop": "rice", "season": "kharif",
  "cause": {"type": "unknown", "name": null},
  "damage_pct": null,
  "ai_confidence": 0.0,
  "photo": {"sha256": "31f388b6867475194d452d1560fb4bca8130d7bac214a72a5695c6b588b663e8", "taken_at": "2026-10-27T08:30:00+05:30", "width": 960, "height": 720},
  "report_by": "2026-10-30T08:30:00+05:30",
  "helpline": "14447",
  "evidence_pdf_url": "/files/claim_FC-20261027-8D7F7F.pdf",
  "cropic_json_url": "/files/claim_FC-20261027-8D7F7F.json"
}
```
*Illustrative* (from `tests/test_crop_loss.py`): a confident diagnosis fills the cause and the damage range, for example `"cause": {"type": "disease", "name": "धान के झुलसा"}, "damage_pct": {"low": 20, "high": 34}, "ai_confidence": 0.87`.

*Illustrative* (same shapes as the fixtures in `tests/test_web.py`): with a confident diagnosis, these fields are filled in. When a banned chemical is flagged, `compliance` lists it:
```json
"diagnosis": {"label": "tomato_early_blight", "name": "Tomato Early Blight", "confidence": 0.91, "source": "efficientnet_b4_cpu",
              "uncertain": false, "invalid_image": false,
              "top3": [{"label": "tomato_early_blight", "name": "Tomato Early Blight", "confidence": 0.91}, ...]},
"crop": "tomato", "severity": "high", "yield_loss": "30-50%",
"market": {"crop": "tomato", "modal_price": 1650.0, "msp": 1500.0, "mandi": "Kolar", "distance_km": 61.3, "trend": "up"},
"compliance": {"allowed": false, "risk_level": "high",
  "violations": [{"name": "Endosulfan", "status": "BANNED", "reason": "Banned since 2011 (Supreme Court order)"}],
  "alternatives": [{"for": "Endosulfan", "name": "Neem oil 5% spray", "type": "botanical", "dosage": "5ml/L water", "source": "ICAR-NBAIR"}], ...}
```

Field notes:
- `diagnosis.uncertain` is true when there is no confident diagnosis. This includes text-only requests (`label: "unknown"`) and low-confidence images (`"uncertain_detection"`).
- `diagnosis.invalid_image` is true when the photo is not a leaf. In that case `treatment` holds the validator's localized message ("This doesn't appear to be a crop leaf...").
- `top3` is only filled by the EfficientNet engine. The current ViT engine returns `[]`.
- `confidence` is between 0 and 1.
- Only a real diagnosis fills `severity`, `yield_loss` and `market`. Otherwise they are `null`, because the agents report placeholders for a default crop and `output_agent` hides them too.
  - `severity` is `"none"`, `"medium"`, `"high"` or `"critical"`.
  - `market.trend` is `"up"`, `"down"` or `"stable"`.
- `crop` is the crop from vision, or else the crop named in the text, or `null`.
- `weather` is `null` only if the knowledge agent produced nothing. `desc` is set only by the OpenWeatherMap source.
- `health.before` and `health.after` are 0 to 100 and feed the bloom chart (before/after treatment). The Plotly figure itself is not sent.
- `final_response` is the full localized text report (with emoji and `\n`).
- `audio_url` (mp3, or a wav fallback) and `pdf_url` point at `GET /files/...`. Either is `null` if the file is missing.
- `market` (the old price block) now carries the real latest price from `market_advice.current`: `modal_price` is `null` when there is no recent price (nothing is made up), `msp` is `null` for crops without an MSP, `mandi` is the district or state the price is for, and `distance_km` is always `null`.

`market_advice` ("sell or wait", `docs/MARKET_AND_LOSS.md` section 2):
- It is `null` when no crop is known (no diagnosis and no crop in the text). A crop we can't price gives `advice: "no_data"` with `current: null` and empty lists. Mapped crops: rice (Paddy(Dhan)(Common)), wheat, maize, tomato, potato, onion, cotton, soybean, groundnut, ragi, sugarcane.
- Prices are Rs/quintal from CEDA (Ashoka University), from AGMARKNET. CEDA's latest data is about October 2025, so show `data_as_of` (string `data_note`).
- `current.level` is `"district"` when the farmer's district has enough history and a recent daily price, else `"state"`. `current.source` is `"ceda"`, or `"import"` when a CSV merged into the snapshot is newer. `as_of` is a date, or `YYYY-MM` if only a monthly price exists.
- `history`: the last 24 monthly modal prices of the same series (for the chart). `season_band`: per calendar month, p25/median/p75 of price ÷ that year's mean over the last 8 years; a month with fewer than 3 years of data is left out. To draw the band in rupees, multiply by the price level, which is `usual_now` ÷ the median of the `current.as_of` month.
- `usual_now`: the band median for the month of `current.as_of` × the mean price of the last 12 months. `outlook.best_month` (1–12) is the month in the next 3 with the highest typical (median) change from the current month; `changes` lists all three. All are `null`/empty without enough history.
- `advice` is the first matching rule: `sell_at_msp` (MSP crop below its MSP), `sell_soon` (tomato, onion), `wait` (typical rise of at least 6% within 3 months and price at or below the usual; `wait_weeks` is set), `sell` (price at or above the band's p75, or prices usually fall in all of the next 3 months), else `sell`.
- `reasons`: `[{key, vars}]` for the `reason_*` strings in `/api/meta`. `vars` are strings; `month` is a month number, so show it with `month_<n>`.
- `best_mandi`: the district of the same state with the highest modal price in the latest month, only when it beats the farmer's district (or the state price) by at least 3%; else `null`.

`loss_record` (crop-loss record, section 3):
- `null` for text-only requests; made for every request with a photo.
- `location.source` is `"photo"` (EXIF GPS), `"device"` (the `lat`/`lon` form fields) or `"district"` (the district centre, approximate), in that order of preference. `accuracy_m` is the EXIF GPS error or the device accuracy, else `null`.
- `season` is `kharif` (Jun–Oct), `rabi` (Nov–Mar) or `zaid` (Apr–May), from the capture time. `cause.type` is `disease`/`pest` for a confident diagnosis (confidence ≥ 0.45, not healthy), `weather` when the text mentions flood, hail, drought and similar, else `unknown`.
- `damage_pct` is `{low, high}` = (100 − `health.before`) ± 7, clamped to 0–100, only for a confident disease or pest diagnosis; else `null`.
- `photo.taken_at` is the EXIF capture time (IST if the photo has no offset), else `null`. `report_by` is the capture time (or `created_at`) + 72 hours. Times are ISO 8601 with offset.
- `evidence_pdf_url` (photo thumbnail, every field, the 72-hour note and the disclaimer) and `cropic_json_url` (a CROPIC-style JSON of the same record) point at `GET /files/...`; either is `null` if writing failed.

### Reading the stream in the browser
```js
const fd = new FormData();
if (file) fd.append("image", file);
fd.append("text", text); fd.append("lang", lang);
fd.append("state", state); fd.append("district", district); fd.append("offline", String(offline));
if (addLocation && coords) { fd.append("lat", coords.latitude); fd.append("lon", coords.longitude); fd.append("accuracy", coords.accuracy); }
const res = await fetch("/api/diagnose", { method: "POST", body: fd });
const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
let buf = "";
for (;;) {
  const { value, done } = await reader.read();
  if (done) break;
  buf += value;
  let i;
  while ((i = buf.indexOf("\n")) >= 0) {
    const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
    if (line) onEvent(JSON.parse(line));   // start | stage | result | error
  }
}
```

---

## 2. `GET /api/meta`

Returns `{"languages", "strings", "states", "season"}`. Real response, abbreviated:
```json
{
  "languages": [
    {"code": "en", "name": "English", "native": "English", "script": "Latin", "tts": "en", "whisper": "en", "translate": "en"},
    {"code": "hi", "name": "Hindi", "native": "हिंदी", "script": "Devanagari", "tts": "hi", "whisper": "hi", "translate": "hi"},
    {"code": "hne", "name": "Chhattisgarhi", "native": "छत्तीसगढ़ी", "script": "Devanagari", "tts": "hi", "whisper": "hi", "translate": "hi"},
    "... 11 total: en hi hne mr bn or pa gu kn te ta"
  ],
  "strings": {"hne": {"brand": "AgriBloom", "tagline": "तुंहर भाखा म फसल के डॉक्टर", "language": "भाखा", "...": "89 keys"}, "en": {}, "...": {}},
  "states": {"Karnataka": ["Bengaluru", "Mysuru", "Davangere", "..."], "Andhra Pradesh": ["Vijayawada", "Guntur", "Visakhapatnam", "..."], "...": "15 states"},
  "season": {"name": "Rabi", "key": "rabi", "crops": [
    {"crop": "rice", "sowing": "November-December", "watch": ["Sheath blight (February)"], "harvest": "March-April"},
    {"crop": "wheat", "sowing": "October-November", "watch": ["Yellow rust (January-February)", "Brown rust (February-March)", "Powdery mildew (January)"], "harvest": "March-April"},
    "..."
  ]}
}
```

- `strings` is `WEB_STRINGS` (language code, then key, then text). `states` is state name to a list of districts.
- `season.key` is `kharif` (Jun–Sep), `rabi` (Oct–Feb) or `spring` (Mar–May). `name` is English, so localize from `key`.
- `crops` lists only the crops that have an entry for the current season. `harvest` may be absent.

## 2b. `GET /api/market?crop=&state=&district=[&offline=true]`
Returns the `market_advice` object alone (same shape as in the diagnose result), so the page can show "sell or wait" before a diagnosis. `crop` is one of our crop keys (`rice`, `wheat`, ...; `paddy`, `corn`, `soyabean` are also understood); `state`/`district` are names from `/api/meta`. With `district` only, the state is looked up. An unknown crop or state gives `advice: "no_data"` (HTTP 200). `offline=true` never touches the network. The first call for a state and crop takes about 1 s (district data) to 9 s (state data only); after that it is served from the 7-day disk cache.

Real response (`crop=rice&state=Chhattisgarh&district=Raipur`) is identical to the `market_advice` shown under the diagnose result above. Real responses from the offline snapshot (empty cache, network disabled; fields abbreviated):
```json
{"crop": "wheat", "state": "Punjab", "current": {"price": 2530, "as_of": "2025-10-16", "level": "state", "source": "ceda"},
 "usual_now": 2615, "outlook": {"best_month": 1, "typical_change_pct": 20.9, "...": "..."}, "advice": "wait", "wait_weeks": 13,
 "reasons": [{"key": "reason_rise_ahead", "vars": {"pct": "21", "month": "1"}}, {"key": "reason_below_usual", "vars": {"pct": "3", "month": "10"}}]}
{"crop": "onion", "state": "Maharashtra", "current": {"price": 1324, "as_of": "2025-10-30", "level": "state", "source": "ceda"},
 "usual_now": 2490, "advice": "sell_soon", "reasons": [{"key": "reason_below_usual", "vars": {"pct": "47", "month": "10"}}]}
```

Data files: `data/market/snapshot.json` (monthly state series 2017 to the latest month for every mapped crop and state; rebuild with `.venv/Scripts/python scripts/build_market_snapshot.py`), `data/market/cache/` (7-day cache of CEDA responses). Official CSV downloads (AIKosh variety-wise daily prices, data.gov.in AGMARKNET, CEDA bulk CSV) merge in with `.venv/Scripts/python scripts/import_market_csv.py FILE.csv`.

## 2c. `GET /api/weather-advice?crop=&state=&district=&lat=&lon=&soil=&stage=&lang=[&offline=true]`
Risk alerts, rain outlook and "when to water" (`docs/WEATHER_AND_WATER.md`). `result.data.weather_advice` from `/api/diagnose` is the same object for the diagnosed crop (or the crop named in the text; `null` when no crop is known). The knowledge agent reuses its Open-Meteo forecast for it, so a diagnosis makes one forecast call per place.

Parameters:
- `crop`: our crop key (`rice`, `wheat`, `maize`, `tomato`, `potato`, `cotton`, `ragi`, …; `paddy`, `corn`, `pepper`/`capsicum` → `chilli` are understood).
- Place: `lat`+`lon` if given (any point; `location.district` is then the nearest district HQ within 150 km, or the `district` you sent), else the `district`'s coordinates, else the state's first district. With none of these, `available: false`.
- `soil`: `sandy` | `loam` (default) | `clay`. `stage`: `early` | `mid` (default) | `late`. `lang` is accepted but unused: every text item is `{key, vars}` for the page to format.
- `offline=true` never calls the network: it serves the last cached forecast (`age_hours` says how old), or `available: false`.

Data: Open-Meteo forecast (10 days, `Asia/Kolkata`), cached 3 h in `data/weather/cache/`; ERA5 archive for the last 30 days and the same window in the previous 10 years (the 10-year series is cached 30 days per location rounded to 0.1°). Cold call about 3 s, cached calls instant. Timeouts 4 s connect, 10 s read; after a network failure Open-Meteo is left alone for 5 minutes.

Real response (`crop=wheat&state=Punjab&district=Ludhiana&soil=loam&stage=early`; `plan` shortened, the run returned 7 entries):
```json
{"available": true, "crop": "wheat", "as_of": "2026-10-27T12:54+05:30", "age_hours": 0.0,
 "location": {"district": "Ludhiana", "lat": 30.9, "lon": 75.86},
 "days": [{"date": "2026-10-27", "rain_mm": 0.0, "rain_chance": 0.0, "tmax": 28.7, "tmin": 16.8},
          {"date": "2026-10-28", "rain_mm": 0.0, "rain_chance": 0.0, "tmax": 29.9, "tmin": 17.0},
          {"date": "2026-10-29", "rain_mm": 0.0, "rain_chance": 8.0, "tmax": 29.4, "tmin": 16.2},
          {"date": "2026-10-30", "rain_mm": 0.0, "rain_chance": 18.0, "tmax": 29.5, "tmin": 18.9},
          {"date": "2026-10-31", "rain_mm": 0.0, "rain_chance": 4.0, "tmax": 30.0, "tmin": 18.8},
          {"date": "2026-11-01", "rain_mm": 0.0, "rain_chance": 0.0, "tmax": 29.5, "tmin": 16.9},
          {"date": "2026-11-02", "rain_mm": 0.0, "rain_chance": 0.0, "tmax": 29.8, "tmin": 15.7}],
 "alerts": [{"id": "wheat-powdery_mildew-2026-10-27", "crop": "wheat", "threat": "powdery_mildew", "type": "disease",
             "level": "high", "from": "2026-10-27", "to": "2026-11-02",
             "reasons": [{"key": "why_mild_dry", "vars": {"days": "7", "from": "2026-10-27", "to": "2026-11-02"}}],
             "action": {"key": "act_powdery_mildew", "vars": {}}}],
 "rain": {"past30_mm": 25.7, "normal30_mm": 26.0, "departure_pct": -1,
          "vs_normal": {"key": "rain_below_normal", "vars": {"pct": "1"}}, "category": "normal",
          "dry_spell": false, "advice": []},
 "irrigation": {"soil": "loam", "stage": "early", "paddy": false,
                "plan": [{"date": "2026-10-27", "action": "irrigate", "amount_mm": 66, "reason_key": "water_dry"},
                         {"date": "2026-10-28", "action": "none", "amount_mm": 0, "reason_key": "water_ok"}, "..."],
                "next": {"date": "2026-10-27", "amount_mm": 66, "litres_per_acre": 267102},
                "summary": {"key": "irrigate_on", "vars": {"day": "2026-10-27", "mm": "66", "litres": "267102"}}},
 "sources": [{"name": "Open-Meteo", "url": "https://open-meteo.com"},
             {"name": "ERA5 reanalysis (Copernicus), via Open-Meteo: past 30 days and normal",
              "url": "https://open-meteo.com/en/docs/historical-weather-api"}]}
```
Other real results from the same run:
- **Rice, Raipur** (a depression bringing about 114 mm over three days):
  - alerts: `blast` high (`why_humid_nights`, 3 days, `act_blast` with `date` 2026-10-28), `brown_spot` high (`why_humid_days`, 5 days), and `heavy_rain` medium (`why_rain_3days` `{"mm": "114", "from": "2026-10-28", "to": "2026-10-30"}`, `act_heavy_rain` `{"date": "2026-10-31"}`).
  - rain: `{"past30_mm": 7.6, "normal30_mm": 101.2, "departure_pct": -92, "category": "large_deficient", "dry_spell": false}`. `dry_spell` is false because the coming rain ends the deficit.
  - irrigation: `paddy: true` with `summary` `paddy_water` and seven `none` days.
- **Tomato, Kolar** (`lat=13.14&lon=78.13`, since Kolar isn't in `utils/locations.py`): one `late_blight` medium alert (`why_humid_days`, 2026-11-01 to 11-02); rain `+34%` `excess`; irrigation `no_water_needed`.

Field notes:
- `alerts` (next 7 days, high first, then soonest):
  - `threat` is one of `blast`, `brown_spot`, `blb`, `late_blight`, `early_blight`, `yellow_rust`, `powdery_mildew`, `whitefly`, `armyworm`, `bollworm`, `heat`, `frost`, `heavy_rain`.
  - `type` is `disease`, `pest` or `weather`.
  - `level` is `high` when the rule holds on at least 1.5× its day threshold, or heat ≥ 45°C, frost ≤ 2°C, or rain ≥ 115.6 mm in a day / 150 mm in 3 days; else `medium`.
  - Reason keys: `why_humid_nights`, `why_humid_days`, `why_rain_wind`, `why_hot_dry`, `why_mild_dry` (vars `days`, `from`, `to`); `why_heat` and `why_cold` (plus `temp`); `why_heavy_rain` (`mm`, `date`); `why_rain_3days` (`mm`, `from`, `to`).
  - Actions are `act_<threat>`. `act_blast`, `act_late_blight`, `act_early_blight` and `act_frost` take a `date` (the first risky day); `act_heavy_rain` takes the day after the rain.
  - Every action's English text passes the compliance agent's banned/restricted-chemical check; one that didn't would be replaced by `act_ask_kvk`.
- `rain`:
  - `departure_pct` = (past30 − normal30) ÷ normal30, as a whole per cent.
  - `category` is IMD's `large_excess` (≥ +60), `excess` (+20…+59), `normal` (−19…+19), `deficient` (−20…−59) or `large_deficient` (≤ −60).
  - `vs_normal` is `rain_above_normal` / `rain_below_normal` with `pct`.
  - `dry_spell` is true for ≥ 7 forecast days under 2.5 mm in Jun–Sep, or a deficient category. The category counts only when the normal is at least 10 mm and less than 25 mm of rain is forecast for the next 7 days.
  - `advice`: `dry_mulch`, `dry_protect`, plus `dry_delay_sowing` and `dry_varieties` in June and July.
- `irrigation.plan`:
  - Seven `{date, action: irrigate|skip_rain|none, amount_mm, reason_key: water_dry|water_rain_soon|water_ok|paddy_water}` entries.
  - The FAO-56 balance is ETc = Kc × ET0 minus 0.8 × rain. Start from the 3–9 cm soil moisture, or half of RAW. Irrigate when the deficit exceeds RAW (sandy 25, loam 45, clay 60 mm), back to field capacity. Skip it when ≥ 10 mm of rain with ≥ 60% chance is forecast in the next 2 days.
  - `next` is the first irrigation (`litres_per_acre` = mm × 4,047).
  - `summary` is `irrigate_on` (`day`, `mm`, `litres`), `skip_rain` (`day`: the rain day), `no_water_needed` or, for rice, `paddy_water` (show `awd_tip` with it).
- `available: false` keeps every key (empty lists, `null` values); show `weather_unavailable`.

## 3. `GET /api/helpline?state=&district=&lang=`
Real response (`state=Chhattisgarh&district=Raipur&lang=en`):
```json
{"national": [{"key": "kisan_call_center", "number": "1800-180-1551", "desc": "Kisan Call Center (Free, 24x7)"},
              {"key": "crop_insurance", "number": "1800-200-7710", "desc": "PM Fasal Bima Yojana"},
              {"key": "soil_health", "number": "1800-180-1551", "desc": "Soil Health Card Helpline"},
              {"key": "pm_kisan", "number": "155261", "desc": "PM-KISAN Support"},
              {"key": "water_helpline", "number": "1800-180-2042", "desc": "Water Resource Helpline"}],
 "kvk": {"name": "KVK Raipur (IGKV)", "district": "Raipur", "phone": null, "lat": 21.25, "lon": 81.63}}
```
`kvk` can be `null`. `desc` is localized by `lang`.

## 4. `GET /api/locate?lat=&lon=`
- Send the browser's GPS coordinates. If `lat`/`lon` are missing, empty or `0,0`, the server falls back to IP geolocation (ip-api.com).
- It reverse-geocodes with Nominatim (5 s timeout) and matches the result to `states` from `/api/meta`.
- If the state matches but the district doesn't, you get the state's first district, the same as the classic UI.

Real response (`lat=21.2514&lon=81.6296`):
```json
{"state": "Chhattisgarh", "district": "Raipur", "source": "gps"}
```
On failure it returns `{"error": "no_location" | "geocode_failed" | "not_in_list", "message": "..."}`, still with HTTP 200. `source` is `"gps"` or `"ip"`.

## 5. `POST /api/followup`
JSON body: `{"question": str, "lang": str, "context": ...}`. For `context`, the simplest option is to send back the `result.data` object from `/api/diagnose`. The server reads `crop`, `diagnosis.name` and `final_response` from it. Also accepted: `{crop, disease, summary, history: [{role, content}]}`, a list of `{role, content}` messages, or a string.

Responses:
- `{"answer": str | null, "available": bool}`
- `available: false` (with `answer: null`) means no LLM backend is configured. Hide the follow-up box in that case.
- An empty question returns 400 `{"error": "empty_question"}`.
- If the LLM call raised an exception, you get `{"answer": null, "available": true, "error": "failed"}`.

Real response, from a run where every LLM backend was rate-limited, so the handler returned its fallback text:
```json
{"answer": "Unable to process. Please consult your local KVK.", "available": true}
```

## 6. `POST /api/transcribe`
Multipart fields: `audio` (a MediaRecorder blob: webm, ogg, wav, mp4 or mp3) and `lang`.
- `lang` is mapped through the language's `whisper` code. A language without one (`or`) is auto-detected.
- The filename and content type are passed to OpenAI speech-to-text (`OPENAI_TRANSCRIBE_MODEL`, default `gpt-4o-mini-transcribe`). If the filename has no usable extension (for example `blob`), the extension is derived from the content type; `audio/opus` maps to `.ogg`.

Responses:
- Success: `{"text": "..."}`.
- Failure: `{"error": "no_key" | "empty_audio" | "empty" | "failed", "message"?: "..."}`.

Real response on this machine, where `OPENAI_API_KEY` is not set:
```json
{"error": "no_key"}
```

## 7. `GET /files/{name}`
Serves only files directly inside `models/outputs/` with the extensions `.mp3` (`audio/mpeg`), `.wav` (`audio/wav`), `.pdf` (`application/pdf`) and, for crop-loss records only (`claim_*.json`), `.json` (`application/json`). Anything else, including path traversal (`..`, `/`, `\`, `:`), returns 404 `{"error": "not_found"}`. Use the `audio_url`, `pdf_url`, `evidence_pdf_url` and `cropic_json_url` values from the result as they are.

---

## Notes and known issues
- Timings on this CPU machine: text-only runs take 3 to 14 s. Image runs take 13 to 35 s, because vision tries cloud and LLaVA fallbacks when it is unsure. Vision-engine warm-up starts in the background at server start and takes 35 to 60 s, so an image request sent right after startup waits for it.
- After a timeout, the pipeline keeps running in its thread until it finishes. The client has already received the `timeout` event.
- **Bug (agents/output_agent.py:232):** when compliance finds a banned or restricted chemical, `_format_response` runs `', '.join(compliance['violations'])`. Those violations are dicts, so the output agent raises `TypeError`. The stream reports it as `{"type":"error","code":"failed"}` right after the compliance stage; `run_pipeline` and the classic UI fail the same way. Until it is fixed, the compliance `data` (`allowed: false`) on the stage event is the only compliance signal for these queries.
