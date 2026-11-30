# Fasal Clinic: weather risk alerts (#4), rain outlook (#3) and irrigation advice (#2)

The design contract. Backend and frontend both build against this file.

## 1. Data: Open-Meteo (free, no key; already used by `agents/knowledge_agent.py`)

- **Forecast**: `https://api.open-meteo.com/v1/forecast`, `forecast_days=10`, `timezone=Asia/Kolkata`.
  - daily: `precipitation_sum`, `precipitation_probability_max`, `temperature_2m_max`, `temperature_2m_min`, `et0_fao_evapotranspiration`, `wind_speed_10m_max`
  - hourly: `relative_humidity_2m`, `temperature_2m`, `soil_moisture_3_to_9cm`
- **Past 30 days and normal**: `https://archive-api.open-meteo.com/v1/archive` (ERA5).
  - Actual rain for the last 30 days, compared with the same 30-day window averaged over the previous 10 years.
  - Cache the normal per location (rounded to 0.1°) and calendar window for 30 days.
- **Cache**:
  - forecasts for 3 h in `data/weather/cache/`
  - polite timeouts
  - offline: use the last cached forecast with its age stated, or return `available: false`

## 2. #4 Forecast risk alerts (`utils/weather_risk.py`)

Deterministic weather rules over the next 7 days, one rule set per crop. Each rule fires over a window of days.

| Threat | Crops | Rule (simplified, literature-based) |
|---|---|---|
| Blast | rice, ragi | ≥2 days with Tmin 20–26°C and mean RH ≥ 90% (or rain ≥ 5 mm) |
| Brown spot | rice | ≥3 days with Tmax 25–32°C and RH ≥ 80% |
| Bacterial leaf blight | rice | rain ≥ 10 mm and wind ≥ 20 km/h, temp 25–34°C |
| Late blight | potato, tomato | Hutton criteria: 2 consecutive days with Tmin ≥ 10°C and ≥ 6 h RH ≥ 90% |
| Early blight | tomato, potato | ≥3 days with Tmax 24–30°C and RH ≥ 80% |
| Yellow rust | wheat | ≥3 days with Tmax 10–20°C and RH ≥ 85% |
| Powdery mildew | wheat, pea, grape | ≥3 dry days at 15–25°C with RH 50–75% |
| Whitefly / leaf curl | tomato, cotton, chilli | ≥4 days with Tmax ≥ 32°C and rain < 2 mm |
| Fall armyworm | maize | ≥4 days at 25–32°C with rain < 5 mm |
| Bollworm | cotton | ≥3 humid warm days (Tmax 28–35°C, RH ≥ 70%) |
| Heat stress | all | Tmax ≥ 40°C on any day |
| Cold / frost | potato, tomato, wheat, chilli | Tmin ≤ 4°C |
| Heavy rain / waterlogging | all | rain ≥ 64.5 mm in a day (IMD "heavy"), or ≥ 100 mm over 3 days |

- **Level**: `high` when the rule holds on ≥ 1.5× its day threshold, or the heavy/heat/frost thresholds are crossed by a wide margin; otherwise `medium`.
- **Alert shape**:
  ```json
  {"id", "crop", "threat": "blast|…", "type": "disease|pest|weather", "level": "high|medium",
   "from": "YYYY-MM-DD", "to": "YYYY-MM-DD",
   "reasons": [{"key", "vars"}],
   "action": {"key", "vars"}}
  ```
- **Actions**: one plain step each. For example, blast: "Keep a fungicide ready; spray tricyclazole 75 WP 0.6 g/L before {date}." Heavy rain: "Do not spray before {date}; clear drains." No banned chemicals: run every action through the existing compliance check.
- Sort by level, then by soonest.

## 3. #3 Rain outlook (`utils/water.py`)

- **Days**: the next 7 days of rain in mm, the chance of rain, Tmax and Tmin.
- **Past 30 days vs normal**: deficit or excess %, with IMD categories:
  - large excess ≥ +60
  - excess +20…+59
  - normal −19…+19
  - deficient −20…−59
  - large deficient ≤ −60
- **Dry spell**: ≥ 7 consecutive forecast days with < 2.5 mm during Jun–Sep, or a deficient or large deficient category. Advice keys:
  - mulch to save moisture
  - give protective irrigation at flowering
  - delay sowing until 25 mm of rain
  - choose short-duration or drought-tolerant varieties

## 4. #2 Irrigation advice (`utils/water.py`)

A simple FAO-56 water balance for the next 7 days:
- **Crop water use**: ETc = Kc × ET0. Use a Kc table per crop for the mid-season default; the page may send a `stage` of `early|mid|late`.
- **Rain**: effective rain = 0.8 × the forecast rain.
- **Soil**: readily available water (RAW) by soil type: `sandy` 25 mm, `loam` 45 mm, `clay` 60 mm (default `loam`).
- **Start**: the starting deficit comes from Open-Meteo `soil_moisture_3_to_9cm` when available, else assume half of RAW.
- **When to water**: irrigate on the first day the deficit exceeds RAW. **Skip** it when ≥ 10 mm of rain with ≥ 60% chance is forecast within the next 2 days; then say why.
- **Amount**: mm, plus litres per acre (1 mm over 1 acre = 4,047 L).
- **Paddy**: keep 2–5 cm of standing water, and suggest AWD (alternate wetting and drying): re-flood when the water drops 15 cm below the surface. Don't use the plain balance.
- **Output**: a 7-day plan, `[{date, action: irrigate|skip_rain|none, amount_mm, reason_key}]`, plus a summary line and the next irrigation date.

## 5. API

- `GET /api/weather-advice?crop=&state=&district=&lat=&lon=&soil=&stage=&lang=` returns:
  ```json
  {"available", "as_of", "location": {"district", "lat", "lon"}, "days": [7 days],
   "alerts": [...], "rain": {"past30_mm", "normal30_mm", "departure_pct", "category", "dry_spell", "advice": [{"key", "vars"}]},
   "irrigation": {"soil", "stage", "plan": [...], "next": {"date", "amount_mm", "litres_per_acre"} | null, "summary": {"key", "vars"}, "paddy": bool},
   "sources": [{"name": "Open-Meteo", "url": "https://open-meteo.com"}]}
  ```
- `POST /api/diagnose`:
  - `result.data` gains `weather_advice`, the same object for the diagnosed crop.
  - The knowledge stage `data` gains `"alerts": {"high": n, "medium": n}`.
- Every text item is a string key plus vars. The page formats it in the farmer's language. Dates are ISO.

## 6. Strings (`utils/i18n.py`, all 11 languages)

- **Navigation and headings**: `nav_weather` (Weather & water), `alerts_title` (Risk alerts for your crop), `alerts_none` (No weather risks for {crop} in the next 7 days), `alert_level_high` (High risk), `alert_level_medium` (Watch).
- **Threats**: `threat_blast`, `threat_brown_spot`, `threat_blb`, `threat_late_blight`, `threat_early_blight`, `threat_yellow_rust`, `threat_powdery_mildew`, `threat_whitefly`, `threat_armyworm`, `threat_bollworm`, `threat_heat`, `threat_frost`, `threat_heavy_rain`.
- **Reasons and actions**: the reason keys (e.g. `why_humid_nights` "{days} humid nights between {from} and {to}"), and one action key per threat.
- **Rain**: `rain_title` (Rain outlook), `rain_next7` (Next 7 days), `rain_chance` (Chance of rain), `rain_past30` (Last 30 days), `rain_vs_normal` ({pct}% {above|below} normal), `rain_cat_large_excess`…`rain_cat_large_deficient`, `dry_spell_title`, and the four dry-spell advice keys.
- **Water**: `water_title` (When to water), `soil_label`, `soil_sandy`, `soil_loam`, `soil_clay`, `stage_label`, `stage_early`, `stage_mid`, `stage_late`, `irrigate_on` (Water on {day}: about {mm} mm, {litres} litres per acre), `skip_rain` (Skip, rain expected on {day}), `no_water_needed` (No watering needed this week), `paddy_water` (Keep 2–5 cm of standing water…), `awd_tip`.
- **Source**: `weather_source_note` (Forecast from Open-Meteo, updated {time}).

## 7. UI

- **New tab "Weather & water"**, second, after Check crop. That makes 5 tabs; on phones still within the bottom-bar limit of 5.
  - Order: **Risk alerts** (laterite for high, haldi for watch; an icon plus a word; the window dates; the action) → **Rain outlook** (a 7-day bar strip of mm with chance-of-rain marks, plus last 30 days vs normal with the IMD category) → **When to water** (a 7-day plan strip: water-drop on irrigate days, a cloud on skip days; the next watering with mm and litres per acre; soil and stage pickers).
  - Pickers default from the last diagnosis, then the saved place and crop, like Sell or wait.
- **The tab gets a laterite badge** when a high alert exists for the selected crop.
- **Check crop slip**: a compact row, "2 weather risks: Blast (high) from Thu → See weather & water".
- **Farm figure**: during knowledge, the weather mast's lamp flashes laterite when there's a high alert, and the readout says "{n} weather risks".
