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
| Leaf check | AI photo check (`gpt-4o-mini` vision, low detail, ~1.5 s): is it a plant, and which crop | Colour and skin-tone rules | Let the disease model decide |
| Disease | Our own fine-tuned Vision Transformer (Google ViT-base, 54 crop-disease classes), on the server's CPU | `gpt-4o-mini` vision takes a second look when ViT is unsure (<35%), or when the photo check sees a different crop or can't name one | "Not sure": ask for a clearer photo, KVK and Kisan Call Centre numbers. Never a confident guess |
| Voice reply | gTTS | OpenAI speech | Text on screen |
| Whole request | Answer | Safe "please say it again" reply | Never an error screen; WhatsApp always gets a 200 |


## The leaf pipeline: two independent AIs that check each other

1. **Is it a leaf, and which crop?** `gpt-4o-mini` vision looks at every photo first. A selfie, a document or a blank screen gets "please send a leaf photo" in the farmer's language. If that check is down, colour and skin-tone rules decide.
2. **Diagnosis:** our own ViT, fine-tuned on 54 crop-disease classes (tomato, potato, maize, wheat, sugarcane, ragi, capsicum, grape, apple and others). It runs on our server, so a diagnosis costs nothing per photo and works even if the AI API is down.
3. **Cross-check:** a ViT label is trusted only when both models agree.
   - ViT unsure (<35%): `gpt-4o-mini` vision takes a second look.
   - The photo check sees a different crop (a rose leaf called "pepper bacterial spot"): second look.
   - The photo check can't name the crop: second look.
   - The second look doesn't confirm it: the answer is "not sure", with the KVK and helpline numbers. Never a confident guess.
4. **Treatment:** `gpt-4o-mini` writes it, then the dose guardrail (never above the label dose) and the banned-pesticide filter check it.

Tested 13 Dec on a garden leaf with holes. Before the cross-check: "bell pepper bacterial spot, 86%". After: "not sure, send a clearer photo" plus the KVK number.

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
