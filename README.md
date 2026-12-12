# KiranaMind

**Speak your stock, not your register.**

A voice-first inventory system for kirana stores. The shopkeeper speaks a Hindi/Hinglish
voice note — "5 kilo chawal aaya, 2 packet biscuit bik gaye" — and the stock ledger
updates itself.

No typing. No training. No new app.

## How it works

```
voice note (.wav/.mp3/.webm)
        |
        v
  POST /api/process            FastAPI
        |
        v
  Whisper large-v3             Groq (speech -> text)
        |
        v
  Gemini 3.5-flash             text -> strict JSON
        |
        v
  dashboard                    stock_in / sold / unknown
```

## Endpoints

| Method | Path | Input | Output |
|--------|------|-------|--------|
| GET | `/api/health` | — | `{"status","ready"}` |
| POST | `/api/transcribe` | audio file | `{"transcript"}` |
| POST | `/api/parse` | form field `text` | inventory JSON |
| POST | `/api/process` | audio file | `{"transcript","parsed"}` |

Swagger UI: `http://localhost:8000/docs`

## Project layout

```
KiranaMind/
├── backend/          FastAPI app (Whisper + Gemini)
└── frontend/         dashboard (HTML/CSS/JS)
```

## Run locally

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env      # add your Groq + Gemini keys
uvicorn app:app --reload
```

Open `frontend/index.html` in a browser, pick a voice note, press Process.

## Environment

`.env` (never committed):

```
GROQ_API_KEY=...
GEMINI_API_KEY=...
GROQ_TRANSCRIBE_MODEL=whisper-large-v3
GEMINI_MODEL=gemini-3.5-flash
ALLOWED_ORIGINS=*          # set to your deployed frontend origin
RATE_LIMIT_PER_MIN=12      # POST /api/* per client per minute
```

## Stack

- **Backend:** Python, FastAPI, Uvicorn, python-multipart, python-dotenv, requests
- **AI:** Groq Whisper large-v3, Google Gemini 3.5-flash
- **Frontend:** HTML5, CSS3, vanilla JS
- **Deploy:** Render / Railway

## Roadmap

1. WhatsApp Business API integration
2. Database persistence (Postgres)
3. Daily voice summary
4. More Indian languages — Odia, Bengali, Telugu

Built during HackOdisha 6.0.
