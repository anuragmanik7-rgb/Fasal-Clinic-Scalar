# Fallbacks: how Fasal Clinic keeps answering

A farmer on a weak phone signal should never see an error or hear silence. Every layer
has a chain of backups. The app moves down the chain on its own and the farmer is not
told which link answered. You can see the live state at `GET /api/fallbacks`.

| Layer | 1st choice | Then | Last resort |
|---|---|---|---|
| Speech to text | OpenAI `gpt-4o-mini-transcribe` with a language hint | Type or Wispr Flow box | Tap a suggested question |
| Understanding | LLM returns JSON (intent, crop, place, offer, distress), validated against our own lists | Keyword rules in 11 languages | "Here's what I can help with" plus an example |
| Safety | Distress phrases (rules) **or** the LLM flag, then a fixed helpline script (no LLM) | Banned-pesticide filter on every answer | Pesticide dose guardrail |
| Wording | LLM rewords a fact sheet; rejected if it adds a number or a banned chemical | Fixed templates (en, hi, mr, hne) + translation | English template |
| Mandi prices | Live AGMARKNET via data.gov.in (today) | Last saved live prices (any age), then the all-India live price | CEDA history + bundled snapshot, then MSP + Kisan Call Centre |
| Weather | Open-Meteo forecast (1 h cache) | Last saved forecast | "Not available right now" + helpline |
| Place | District picked or spoken | Village lookup (Open-Meteo geocoder, 10 states): "Abhanpur" → Raipur | Ask for the district once |
| Leaf check | AI plant check (`gpt-4o-mini`, low detail, ~1.5 s) | Colour rules | Let the disease model decide |
| Disease | On-device image model | AI vision when the model is unsure | "Not sure": ask for a clearer photo, KVK |
| Voice reply | gTTS | OpenAI speech | Text on screen |
| Whole request | Answer | Safe "please say it again" reply | Never an error screen; WhatsApp always gets a 200 |

## Timeouts and back-off

- Live prices: 4 s connect, 8 s read. After a failure, no calls for 10 minutes; saved prices answer meanwhile.
- CEDA: same 10-minute back-off; responses kept 7 days.
- Voice diagnosis: 30 s cap, then the app asks for a photo.
- Geocoder: 3 s / 5 s; misses are not retried for 6 hours; hits are kept on disk.
- LLM availability is checked once a minute, not per request.

## Things that never depend on an LLM

- The distress reply and the helpline numbers (Tele-MANAS 14416, Kisan Call Centre 1800-180-1551, 112).
- Prices, MSP, the fair-price verdict and the better-mandi suggestion: computed from data, then only worded.
- The 72-hour crop-loss countdown (from Open-Meteo storm codes and the event date).
- Banned-pesticide refusals.

## Hosting

Cloud Run (asia-south1) with one instance always warm, so there's no cold start. Keys live in Secret Manager only.
