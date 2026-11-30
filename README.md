# 🌾 Fasal Clinic — voice-first AI farm assistant

**Build for Bharat (Scaler) 2026, Round 2** | Theme: Livelihoods and small business

> Tap the mic, ask in your own language — "धान बेचूं या रुकूं?", "कल बारिश होगी?", "खेत में पानी कब दूं?",
> "पत्ते पीले हो रहे हैं" — and hear the answer: mandi price vs MSP, rain and disease-risk alerts, irrigation advice,
> crop diagnosis (by symptoms or a photo), a crop-loss record for insurance, and helplines. 11 languages.

## ▶️ Run it (Docker)

You need only Docker (Docker Desktop on Windows/macOS). No API keys and no `.env` file are needed to start.

```bash
git clone https://github.com/anuragmanik7-rgb/Fasal-Clinic-Scalar.git fasal-clinic
cd fasal-clinic
docker compose up --build
```

Open **http://localhost:8000**. The first build takes about 5–10 minutes (it downloads CPU-only PyTorch and the
other packages); later starts take seconds, and the crop model finishes loading about 20 s after the page appears.
A "Download ZIP" of the repo works too: the model is in the repo as plain files (no Git LFS).

Without keys, the page, crop-photo diagnosis with our own model, weather & water advice and mandi prices all work;
features that need a key say the key is not set. For AI answers and server-side voice transcription, copy
`.env.example` to `.env`, put in your `OPENAI_API_KEY`, and run
`docker compose up` again. Stop with `Ctrl+C`, or `docker compose down`.

## 🎙️ Voice-first

Farmers speak instead of typing: tap the mic, ask in your own language (photo check, weather & water, sell or wait,
crop-loss record, helpline), and hear the answer read back. With `OPENAI_API_KEY` set the server transcribes the voice
note; without it the app uses the browser's own speech recognition where available, or a text box. The API is
described in [`docs/VOICE_API.md`](docs/VOICE_API.md).

> Built on the open AgriBloom project by Sak3th2004 (github.com/Sak3th2004/AgriBloom-Agentic-ET2026); the
> voice-first layer, web app, weather/water/market/crop-loss modules and languages were written by our team.

### ✍️ Written during the hackathon (Round 2, 27–30 Nov 2026)

About 3,800 lines of new code on top of the open AgriBloom base:

| File | Lines | What it does |
|------|------:|--------------|
| `utils/voice_intent.py` | 585 | Understands a spoken question: intent, crop, district; memory across turns; asks back when something is missing |
| `utils/voice_replies.py` | 617 | Short spoken answers in 11 languages from real data (mandi vs MSP, rain, irrigation, diagnosis, helplines) |
| `web/server.py` (section 6b) | ~270 | `/api/voice`, `/api/voice/status`, OpenAI `gpt-4o-mini-transcribe` speech-to-text with language hints |
| `web/frontend/src/components/Ask.tsx` | 664 | Voice-first screen: one mic, conversation, spoken replies, hand-over from every tab |
| `web/frontend/src/components/VoiceCards.tsx` | 208 | Answer cards (price, weather, diagnosis) under each spoken reply |
| `web/frontend/src/components/SpeakBar.tsx` | 65 | "Tell us your problem out loud" bar at the top of every tab |
| `web/frontend/src/lib/voice.ts` | 396 | Mic recording with silence auto-stop, server or browser speech recognition, spoken playback |
| `utils/i18n.py` (voice + pitch strings) | ~440 | All new screen text in 11 languages, incl. Chhattisgarhi |
| `tests/test_voice.py` | 479 | 70 tests for the voice layer |
| `Dockerfile`, `docker-compose.yml`, `.github/workflows/compose-smoke.yml` | 126 | One-command start with no keys; CI clones the repo and checks the app opens on port 8000 |

---

## 🚀 Features

| Feature | Description |
|---------|-------------|
| 🎙️ **Voice-first** | One mic: speak a question, hear the answer; remembers crop and district; asks back when something is missing |
| 🗣️ **Speech to text** | OpenAI `gpt-4o-mini-transcribe`; without a key, the browser's own speech recognition |
| 🔬 **Crop-disease model** | ViT, 54 classes, runs locally on CPU (bundled, no API cost) |
| 🧠 **OpenAI fallback (gpt-4o-mini)** | Understands questions, words answers, reads photos of crops outside the model |
| 💰 **Sell or wait** | Live mandi prices (CEDA–AGMARKNET) vs MSP and the 2-year seasonal range, better nearby mandi |
| 🌦️ **Weather & water** | 7-day forecast, rain vs normal, crop disease-risk alerts, FAO-56 irrigation calculation |
| 🧾 **Crop-loss record** | Photo, GPS and PDF for PMFBY insurance claims |
| 🛡️ **CIB&RC Compliance** | 46 banned pesticides blocked automatically |
| 🌍 **11 languages** | Hindi, Marathi, Chhattisgarhi, Bengali, Odia, Punjabi, Gujarati, Kannada, Telugu, Tamil, English |
| 📶 **Offline Ready** | Diagnosis runs on the local model; prices and weather are cached |
| 📚 **ICAR Knowledge Base** | RAG-powered disease advisories from ChromaDB |
| 🧪 **Fertilizer Calculator** | ICAR NPK recommendations with cost estimate |
| 📞 **Helpline & KVK Finder** | Emergency contacts + nearest advisory center |
| 📅 **Crop Calendar** | Seasonal disease warnings and sowing schedules |
| 🎙️ **Voice Output** | Text-to-speech in farmer's language |
| 📄 **PDF Reports** | Professional advisory reports for record |

## 🌾 Crops Supported

**Tier 1 (bundled ViT model — 54 classes):** see `models/checkpoints/vit_crop_disease/label_map.json`

**Tier 2 (OpenAI Vision, needs a key):** other crops — pulses, groundnut, mustard, mango, banana, etc.

**Voice, prices and weather:** rice, wheat, maize, tomato, potato, onion, cotton, soybean, groundnut, ragi, sugarcane

## 🏗️ Architecture

```
5-Agent LangGraph Pipeline:
┌─────────────┐   ┌─────────────┐   ┌──────────────┐   ┌────────────┐   ┌────────────┐
│ Orchestrator │──▶│   Vision    │──▶│  Knowledge   │──▶│ Compliance │──▶│   Output   │
│  (Router)    │   │ (ViT model  │   │ (Weather+RAG)│   │ (CIB&RC)   │   │ (Format)   │
└─────────────┘   │ + OpenAI)    │   └──────────────┘   └────────────┘   └────────────┘
                  └─────────────┘
```

## 📂 Project Structure

```
Fasal Clinic-Agentic-ET2026/
├── agents/                    # 5 LangGraph agents
│   ├── orchestrator_agent.py  # Request router + language detection
│   ├── vision_agent.py        # Two-tier disease detection
│   ├── knowledge_agent.py     # Weather + market + RAG
│   ├── compliance_agent.py    # CIB&RC pesticide guardrails
│   └── output_agent.py        # Response formatting + voice
├── compliance/                # Regulatory databases
│   ├── banned_pesticides.json # 46 banned chemicals
│   ├── mrl_limits.json        # FSSAI limits
│   └── safe_alternatives.json # ICAR-approved bio-control
├── knowledge_base/            # RAG knowledge
│   ├── crop_diseases.json     # ICAR disease advisories
│   └── build_knowledge_db.py  # ChromaDB builder
├── models/
│   └── train_model.py         # EfficientNet-B4 training pipeline
├── data/
│   └── prepare_dataset.py     # Dataset unification script
├── utils/                     # Utility modules
│   ├── genai_handler.py       # LLM integration (NVIDIA → OpenAI → Ollama)
│   ├── image_validator.py     # Crop leaf validation
│   ├── translator.py          # Multilingual translation
│   ├── crop_calendar.py       # Seasonal advisory
│   ├── fertilizer_calc.py     # NPK calculator
│   └── helpline.py            # Emergency contacts
├── ui/
│   └── app.py                 # Gradio web interface
├── tests/
│   ├── test_all.py            # agents, compliance, utils
│   └── test_voice.py          # voice intents and replies
├── docs/                      # Documentation
├── main.py                    # Application entry point
├── requirements.txt           # Python dependencies
└── .env.example               # Environment template
```

## ⚡ Quick Start without Docker

```bash
# 1. Setup (Python 3.12, CPU-only PyTorch)
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-local.txt

# 2. Optional: keys
cp .env.example .env    # add OPENAI_API_KEY for AI answers and server voice transcription

# 3. Run
python -m uvicorn web.server:create_app --factory --port 8000
# Open http://localhost:8000
```

## 🖥️ New web interface

`python main.py` now serves a new interface at http://localhost:7860. The original Gradio app is still available at
`/classic/`, or run it alone with `python main.py --classic`.

- **Live farm figure:** an isometric model farm where a drone carries your request through the five agents as they run:
  the irrigation gates (routing), the paddy field (vision), the weather mast, KVK office and mandi (knowledge), the
  checkpost (banned-pesticide check) and the village loudspeaker (your advice).
- **11 languages**, including **Chhattisgarhi (छत्तीसगढ़ी)**. Chhattisgarhi uses a Hindi voice for audio.
- **Backend:** FastAPI in `web/server.py`. `POST /api/diagnose` streams each agent's progress as NDJSON. See
  `web/API.md`.
- **Frontend:** React + Tailwind in `web/frontend/`, bundled into one file at `web/static/index.html`. To rebuild it
  (Git Bash, from `web/frontend`):

  ```bash
  pnpm install
  pnpm exec parcel build index.html --dist-dir dist --no-source-maps
  pnpm exec html-inline dist/index.html > bundle.html && cp bundle.html ../static/index.html
  ```

  For a live preview, run `pnpm dev` (it proxies `/api` to port 7860) and open `/?mock=1` to work without the backend.
  To review the farm figure on its own, run `node scripts/farm-page.mjs` (it writes `figure-check/farm.html`) or open
  `/figure-test.html` on the dev server to play scripted runs.

## 🏋️ Training

```bash
# Download datasets to data/raw/ then:
python data/prepare_dataset.py
python models/train_model.py --data_dir data/unified --epochs 50 --batch_size 32
```

## 🧪 Tests

```bash
python -m pytest tests -v  # 229 passed, 5 skipped (the skipped ones need a trained EfficientNet checkpoint)
```

## 🛡️ Compliance

All recommendations pass through a **deterministic** (non-LLM) compliance engine:
- 46 banned pesticides from CIB&RC are blocked
- FSSAI MRL limits enforced
- Safe ICAR-approved alternatives suggested
- Full audit trail for every check

## 👥 Team

**Build for Bharat (Scaler) 2026** — Fasal Clinic Team

---

*Helpline: Kisan Call Center 1800-180-1551 (Free, 24x7)*
