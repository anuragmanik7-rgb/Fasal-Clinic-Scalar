# 🌾 Fasal Clinic: a voice-first farm assistant for India's small farmers

[![tests](https://github.com/anuragmanik7-rgb/Fasal-Clinic-Scalar/actions/workflows/tests.yml/badge.svg)](https://github.com/anuragmanik7-rgb/Fasal-Clinic-Scalar/actions/workflows/tests.yml)
[![docker compose smoke test](https://github.com/anuragmanik7-rgb/Fasal-Clinic-Scalar/actions/workflows/compose-smoke.yml/badge.svg)](https://github.com/anuragmanik7-rgb/Fasal-Clinic-Scalar/actions/workflows/compose-smoke.yml)

**Speak in your language. Know what to do.** A farmer asks out loud ("धान बेचूं या रुकूं?", "ಎಲೆ ಹಳದಿ ಆಗ್ತಿದೆ",
"ओले से फसल खराब हो गई") and hears the answer back in the same language: is the trader's price fair, what is wrong with
this leaf and what is safe to spray, and how to file a crop-loss claim inside the 72-hour window.

| | |
|---|---|
| **Live** | **https://fasal-clinic-280193226731.asia-south1.run.app** (always on, opens listening) |
| **WhatsApp** | Send `join bright-blanket` to **+1 415 523 8886**, then say "hi" or send a voice note |
| **Languages** | Spoken in 7 (Hindi, English, Chhattisgarhi, Marathi, Kannada, Telugu, Tamil); screen text in 11 (adds Bengali, Odia, Punjabi, Gujarati) |
| **Proof** | 42/42 language eval ([EVAL.md](docs/EVAL.md)) · 279 automated tests (badge above) · leaf model accuracy ([MODEL.md](docs/MODEL.md)) · every fallback ([FALLBACKS.md](docs/FALLBACKS.md)) |
| **Full write-up** | [Architecture & Depth (PDF, 17 pages, 44 sources)](docs/Fasal_Architecture_and_Depth.pdf) |

## Why voice, for this user

- **Who:** India has 16.8 crore farm holdings; 88.44% (about 14.9 crore) are small and marginal (Agriculture Census
  2021–22, draft).
- **How they already ask for help:** by talking. The Kisan Call Centre takes about 54.7 lakh calls a year, but only
  6 AM–10 PM (PIB). In an IRRI farmer survey in Odisha, WhatsApp was farmers' favourite digital channel.
- **Why not typing:** hands are muddy and the farmer is in the field; typing Kannada or Marathi script on a phone is
  slow. Speaking a question takes seconds.
- **So voice is the whole interface, not an add-on:** the page opens listening, the farmer can interrupt mid-answer
  (barge-in), every tab has a "tell us out loud" bar, and WhatsApp voice notes are answered in the language spoken.

## What it does: three money moments

| Moment | Farmer says | Hears back | What makes it trustworthy |
|---|---|---|---|
| **Sell or wait** | "व्यापारी 2100 दे रहा है, सही है?" | Live mandi price vs MSP, the offer checked, a better mandi nearby | Numbers come from AGMARKNET and the MSP table, never from the AI |
| **Leaf doctor** | "ಎಲೆ ಮೇಲೆ ಕಲೆ ಇದೆ" + photo | Disease, safe treatment, what never to spray, a downloadable report; or "not sure, send a clearer photo" | Our own ViT model + an independent second opinion; banned chemicals blocked by plain code |
| **72-hour claim** | "ओले से धान खराब हो गया" | Hours left, three steps, the PMFBY claim message pre-filled, 14447 one tap away | Weather data confirms the event; crop, date and GPS filled in |

Plus weather and watering advice (FAO-56), the right helpline, and a fixed, human-written crisis script (no AI) with
one tap to Tele-MANAS 14416 if a farmer sounds hopeless. Asking about a leaf on the Ask page takes the farmer straight
to Crop check to upload the photo.

## Architecture

```mermaid
flowchart LR
  A["🎙️ Web mic / WhatsApp voice note"] --> B["Speech to text<br/>gpt-4o-mini-transcribe + Whisper language check"]
  B --> C["Understand<br/>keyword rules in 11 languages, then gpt-4o-mini JSON, checked"]
  C --> D["Compute from data<br/>AGMARKNET · MSP · Open-Meteo · our ViT model"]
  D --> E["Check<br/>no new numbers · label dose only · banned list"]
  E --> F["🔊 Spoken reply + card<br/>gTTS in the farmer's language"]
  B -. fails .-> B2["Browser speech / type box"]
  C -. fails .-> C2["Rules alone, then fixed templates"]
  D -. no price today .-> D2["Nearby mandis → state → all-India average → MSP + Kisan Call Centre"]
  D -. unsure leaf .-> D3["Second opinion, else 'not sure' + KVK number"]
  F -. fails .-> F2["OpenAI speech, then text"]
```

No single point of failure: every layer has a fallback, listed with timeouts in [FALLBACKS.md](docs/FALLBACKS.md).
Live proof: `GET /api/fallbacks` on the deployed site shows which link of each chain is active.

### What is ours, beyond the APIs

| Piece | Where |
|---|---|
| Fine-tuned Vision Transformer, 54 classes, runs on CPU with no API cost | `models/checkpoints/vit_crop_disease/`, [MODEL.md](docs/MODEL.md) |
| Intent, crop, place and offer understanding in 11 languages, with memory across turns | `utils/voice_intent.py` |
| Spoken replies built from real data; AI wording rejected if it adds a number or a banned chemical | `utils/voice_replies.py` |
| Fair-price verdict, better-mandi search, seasonal sell-or-wait | `utils/market_data.py`, `utils/live_prices.py` |
| PMFBY 72-hour claim builder | `utils/crop_loss.py` |
| FAO-56 irrigation and disease-risk alerts | `utils/water.py` |
| Banned-pesticide and dose guardrail (plain code, not an AI) | `agents/compliance_agent.py`, `compliance/` |
| WhatsApp bot with signature check and language routing | `utils/whatsapp_bot.py` |
| Members-only WhatsApp gate: operator switch, register/remove numbers (admin PIN from Secret Manager) | `utils/wa_access.py` |
| Downloadable leaf report in 11 languages | `web/frontend/src/components/LeafReport.tsx` |

## How it compares

|  | Kisan Call Centre | Kisan e-Mitra | FarmerChat | Plantix | **Fasal Clinic** |
|---|---|---|---|---|---|
| Voice in local language | ✓ humans, 6 AM–10 PM | ✓ 11 languages | ✓ | ✕ photo app | ✓ 7 spoken, 24x7, WhatsApp |
| Is the trader's price fair? | ~ prices by phone | – | planned | – | ✓ verdict + better mandi |
| Leaf disease | ✓ experts, by phone | – | ✓ | ✓ | ✓ two checks must agree |
| 72-hour PMFBY claim | – | ~ answers PMFBY questions | – | – | ✓ pre-filled + 14447 |
| Crisis safety net | – | – | – | – | ✓ Tele-MANAS 14416 |

**Who pays:** the state agriculture department, as a line item next to its drone programme (Namo Drone Didi): we tell
each drone what to spray, where and how much, and we never sell inputs, so advice stays neutral. **Done so far:** a
small Raipur pilot with 2–3 farmers, who were very happy with the results.

## Risks and how we handle them

| Risk | What we do |
|---|---|
| A wrong leaf diagnosis | Two independent checks must agree, otherwise "not sure" + KVK number; 0 confident wrong answers on our outside test ([MODEL.md](docs/MODEL.md)) |
| A wrong or missing price | Only data sources quote prices; the fallback chain ends at MSP + Kisan Call Centre, never a made-up number |
| Unsafe chemical advice | Banned list and label-dose guardrail in plain code on every answer |
| Noisy dialect audio | Language detected first; text box and suggested questions always there; field testing in Chhattisgarhi is next |
| AI or API outage or cost | Rules and fixed templates answer without the AI; each service is swappable (Bhashini or Sarvam next) |
| Privacy | Keys only in Google Secret Manager; WhatsApp context held in memory, not a database; no data sold |

Honest limits: the 42/42 eval questions were typed, so speech recognition comes on top; the leaf model is strongest
on the crops in its label map.

## ▶️ Run it (Docker)

You need only Docker. No API keys and no `.env` file are needed to start.

```bash
git clone https://github.com/anuragmanik7-rgb/Fasal-Clinic-Scalar.git fasal-clinic
cd fasal-clinic
docker compose up --build
```

Open **http://localhost:8000**. The first build takes about 5–10 minutes (CPU-only PyTorch); the crop model finishes
loading about 20 s after the page appears. The model is in the repo as plain files (no Git LFS), so "Download ZIP"
works too.

Without keys, the page, crop-photo diagnosis with our own model, weather and water advice and mandi prices all work.
For AI answers and server-side voice transcription, copy `.env.example` to `.env`, add `OPENAI_API_KEY`, and run
`docker compose up` again.

## ⚡ Run without Docker

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-local.txt
cp .env.example .env    # optional: OPENAI_API_KEY
python -m uvicorn web.server:create_app --factory --port 8000
```

**Frontend** (React + Tailwind in `web/frontend/`, bundled into `web/static/index.html`):

```bash
cd web/frontend && pnpm install
pnpm exec parcel build index.html --dist-dir dist --no-source-maps
pnpm exec html-inline dist/index.html > bundle.html && cp bundle.html ../static/index.html
```

**Deploy** (Google Cloud Run, as the live site runs):

```bash
gcloud run deploy fasal-clinic --source . --region asia-south1 --port 8000 \
  --memory 4Gi --cpu 2 --cpu-boost --min-instances 1 --max-instances 2 --allow-unauthenticated
```

## 🧪 Tests and evals

```bash
python -m pytest tests -q              # 279 passed, 5 skipped
python scripts/eval_languages.py       # the 42-question language eval (docs/EVAL.md); needs the server running
python scripts/eval_vit_outside.py     # the raw leaf model on outside photos (docs/MODEL.md)
```

## 📂 Project layout

```
agents/            vision (ViT + second opinion), knowledge, compliance (banned list), orchestrator, output
utils/             voice_intent, voice_replies, market_data, live_prices, crop_loss, water, pdf_audit, i18n
web/server.py      FastAPI: /api/voice, /api/diagnose (NDJSON), /api/fallbacks, WhatsApp webhook
web/frontend/      React app: Ask (voice), Crop check, Weather & water, Sell or wait, Crop loss, Leaf reports, Why
models/checkpoints/vit_crop_disease/   the fine-tuned ViT (54 classes)
compliance/        banned pesticides (CIB&RC), MRL limits, safe alternatives
docs/              architecture PDF, EVAL, FALLBACKS, MODEL, VOICE_API, MARKET_AND_LOSS, WEATHER_AND_WATER
tests/             287 tests: voice, market, live prices, crop loss, weather, web, WhatsApp, compliance
```

---

*Kisan Call Centre: 1800-180-1551 (free, 6 AM–10 PM) · Tele-MANAS: 14416 (free, 24x7) · PMFBY crop-loss line: 14447*
