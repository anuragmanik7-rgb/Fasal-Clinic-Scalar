# Voice-first API contract (Scaler "Build for Bharat" Round 2)

The farmer's main way in is speaking. One tap on the mic, speak in their language, hear the answer back.
Every existing feature stays (photo check, weather & water, sell-or-wait, crop-loss record, helpline, follow-up);
voice is the front door to all of them.

## Speech to text
`POST /api/transcribe` (exists): multipart `audio`, `lang`. Uses OpenAI `gpt-4o-mini-transcribe`
(`OPENAI_TRANSCRIBE_MODEL`). Returns `{text}` or `{error: "no_key" | "empty_audio" | "failed" | "empty"}`.

## Voice status
`GET /api/voice/status` → `{"stt": bool, "llm": bool, "tts": true, "stt_model": str|null, "llm_model": str|null}`
- `stt`: `OPENAI_API_KEY` is set (server-side transcription available).
- `llm`: an LLM backend is available (`utils.genai_handler.is_genai_available()`).
- The frontend uses server STT when `stt` is true; otherwise the browser's own speech recognition
  (Chrome/Edge `webkitSpeechRecognition`) if present; otherwise it shows "key not set" and a text box.

## Ask by voice
`POST /api/voice` JSON:
```json
{
  "text": "धान बेचूं या रुकूं?",
  "lang": "hi",
  "state": "Chhattisgarh", "district": "Raipur",
  "context": {"crop": "rice", "state": "Chhattisgarh", "district": "Raipur", "last_intent": "market"},
  "history": [{"role": "farmer", "content": "..."}, {"role": "assistant", "content": "..."}]
}
```
All fields except `text` and `lang` are optional. `state`/`district` are the place the farmer picked in the app;
`context` is what the previous reply returned (crop/place carried between turns).

Response:
```json
{
  "intent": "diagnose | photo | market | weather | water | loss | helpline | chat | unclear",
  "slots": {"crop": "rice", "state": "Chhattisgarh", "district": "Raipur", "problem": "yellow leaves"},
  "reply": "Short spoken answer in the farmer's language, at most ~60 words, numbers kept as digits.",
  "audio": "/files/voice_xxx.mp3",
  "need": null,
  "card": {"type": "market", "data": {}},
  "goto": null,
  "context": {"crop": "rice", "state": "Chhattisgarh", "district": "Raipur", "last_intent": "market"},
  "ai": true
}
```
- `intent`
  - `diagnose`: farmer describes symptoms in words → run the existing pipeline with text only (no image), reply = disease + safe treatment summary. `card.data` = the pipeline's final result (same shape as the `/api/diagnose` final `result` event `data`).
  - `photo`: farmer asks to check a photo ("फोटो देखो") → `need: "photo"`; the app opens the camera/photo picker and sends photo + transcript to the existing `/api/diagnose`, then plays that result's audio.
  - `market`: sell-or-wait → `card.data` = `/api/market` payload.
  - `weather`: rain/forecast/risk alerts → `card.data` = `/api/weather-advice` payload; reply leads with alerts and the rain outlook.
  - `water`: irrigation → same `/api/weather-advice` payload; reply leads with the irrigation advice.
  - `loss`: crop-loss / insurance record → reply explains, `goto: "loss"`.
  - `helpline`: KVK / Kisan helpline → `card.data` = `/api/helpline` payload.
  - `chat`: general farming question → LLM answer (existing follow-up logic); without an LLM, a polite "key not set" reply.
  - `unclear`: couldn't understand → reply asks them to say it again, with an example.
- `need`: what's missing before answering: `"crop" | "place" | "photo" | null`. The reply already asks for it by voice
  (e.g. "कौन सी फसल?" / "कौन सा ज़िला?"); the app also shows a picker. The next turn's text fills the gap
  (context carries the rest).
- `goto`: optional section to open: `"check" | "weather" | "market" | "loss" | "help"`.
- `audio`: TTS of `reply` (gTTS, same voices as today; Chhattisgarhi uses the Hindi voice). `null` if TTS failed.
- `ai`: whether an LLM was used for understanding/wording (false = keyword rules + templates).
- Works with no keys: keyword intent rules (hi, mr, hne, en at least) + reply templates. With `OPENAI_API_KEY`,
  intent/slots come from `gpt-4.1-nano` (JSON) and the reply is worded by it from the structured facts
  (never inventing numbers; banned-pesticide rule still applies).

## Ownership while building (parallel work, don't edit others' files)
- Backend agent: `web/server.py` (new routes only), new `utils/voice_intent.py`, `utils/voice_replies.py`, `tests/test_voice.py`.
- Frontend agent: `web/frontend/**`, `web/static/index.html` (build output), voice UI strings in `utils/i18n.py`.
- Infra agent: `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `README.md`, `.github/**`, `models/**`.
