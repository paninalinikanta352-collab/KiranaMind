# KiranaMind

**Speak your stock, not your register.**

A voice-first inventory notebook for kirana stores. The shopkeeper speaks a Hindi/Hinglish
note — *"5 kilo chawal aaya, 2 packet biscuit bik gaye"* — and KiranaMind turns it into
structured stock movement he can review and correct before anything is saved.

No typing. No account. No training.

Built at **HackOdisha 6.0**.

---

## The problem

A kirana store's stock lives in a notebook, in the owner's head, or nowhere. Writing it down
costs counter time he does not have, one-handed, mid-sale, on a mid-range Android phone.
So the ledger is written hours late or never, and shrinkage is discovered a month later.

He already talks about his stock all day. KiranaMind listens to that instead of asking him
to fill a form.

## What it does

```
voice note  ──►  Whisper (Groq)  ──►  transcript  ──►  Gemini  ──►  stock_in / sold / unknown
                                                                        │
                                                      review & fix rows │  nothing is saved yet
                                                                        ▼
                                                          Confirm & save  ──►  local ledger
```

Three workflows, one pipeline:

| mode | input | output |
|---|---|---|
| **Voice → stock** | recorded note or audio file | transcript + inventory rows |
| **Voice → text** | recorded note or audio file | transcript only |
| **Text → stock** | pasted Hinglish note | inventory rows |

Everything lands in an editable review screen first: fix the transcript, fix item names,
quantities and units, move a row between *stock added*, *sold* and *needs review*, add or
delete rows. Nothing is stored until **Confirm & save update**. Discard throws it away.

## Demo — 90 seconds

1. First run opens **Set up your shop** — type a shop name, tap *Start selling*. The sidebar,
   page title and browser tab all read that name. No OTP, no account.
2. Dashboard: *Today's updates*, *This week* versus last week, *Top mover*, *Attention* (the
   age of the oldest unreviewed item).
3. Tap the record button, say **"5 kilo chawal aaya, 2 packet biscuit bik gaye"**, stop, press
   *Process voice note*.
4. The review screen shows the transcript and three groups. Change `biscuit` to `biscuits`,
   fix a quantity, move one row to *Needs review*.
5. **Confirm & save update** — the dashboard counters, inventory ledger and activity list move.
6. Switch language to हिंदी or ଓଡ଼ିଆ: the UI translates, and the work in progress survives.
7. *Activity* → search, filter by workflow, export the JSON backup.

## Architecture

```
┌──────────────────────────────┐         ┌─────────────────────────────────────┐
│  frontend/                   │  HTTPS  │  backend/                           │
│  static HTML/CSS/JS          │ ──────► │  FastAPI + Uvicorn                  │
│  · review-before-save        │         │  · upload validation (10 MB, 1 MB   │
│  · IndexedDB ledger          │ ◄────── │    chunks, uuid names, unlink)      │
│  · en / hi / or              │  JSON   │  · rate limit 12 POST/min per client│
│  · CSP, no build step        │         │  · Groq Whisper large-v3            │
└──────────────────────────────┘         │  · Gemini 3.5-flash + ladder       │
                                         └─────────────────────────────────────┘
                                                       │              │
                                              api.groq.com   generativelanguage
```

**Why two models.** Whisper is the strongest free-tier Hinglish STT; Gemini follows a strict
JSON schema far better than a small local model. Split, either one can be swapped without
touching the other.

**Why local-first.** Zero onboarding and zero account. The ledger lives in the browser
(IndexedDB), the shop profile in `localStorage`. Only audio crosses the network, and it is
deleted the moment it has been transcribed.

## Repository layout

```
KiranaMind/
├── backend/
│   ├── app.py              FastAPI app — routes, parser, Gemini ladder
│   ├── providers.py        Gnani Vachana + Groq ASR chain
│   ├── verify_partners.py  offline proof of the provider chain, no keys needed
│   ├── requirements.txt    pinned to the tested versions
│   ├── .env.example        copy to .env and add your keys
│   └── uploads/            transient; every file is unlinked after use
├── frontend/
│   ├── index.html          shell, dashboard, review panel, setup dialog
│   ├── app.js              state machine, recorder, review flow, dashboard
│   ├── storage.js          IndexedDB wrapper (list / save / import / remove)
│   ├── i18n.js             en / hi / or dictionary + static DOM translation
│   ├── styles.css          layout, summary strip, shop profile, dark mode
│   ├── serve.ps1           zero-dependency local static server on :5500
│   └── phone.html          phone-frame preview of the dashboard
├── brand/                  generator for the icon set and cover art (outputs are
│                           kept out of the repo; one command rebuilds them)
├── docs/                   screenshots a judge can check without a terminal
├── render.yaml             one-click Render blueprint for the API
├── PARTNERS.md             sponsor tracks: what is wired, where, how to verify
└── README.md
```

## Quick start

### 1. Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows;  source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
copy .env.example .env          # then paste your Groq + Gemini keys
uvicorn app:app --reload --port 8000
```

- API: <http://127.0.0.1:8000>
- Swagger: <http://127.0.0.1:8000/docs>
- Health: `GET /api/health` → `{"status":"live","ready":true}`

### 2. Frontend

```powershell
cd frontend
powershell -NoProfile -ExecutionPolicy Bypass -File .\serve.ps1
```

Open <http://localhost:5500>. Use **localhost**, not `127.0.0.1` — the PowerShell listener is
registered for the `localhost` prefix only. Opening `index.html` directly as a `file://` URL
also works, except microphone recording needs a secure origin.

Point the frontend at another backend by changing the `api-base-url` meta tag in `index.html`.
If you change it to a non-localhost host, add that origin to the CSP `connect-src` in the same
file or the browser will block every request.

### 3. API keys

| key | where | required | what it does |
|---|---|---|---|
| `GEMINI_API_KEY` | <https://aistudio.google.com/apikey> | yes | Gemini parsing |
| `GNANI_API_KEY` | <https://docs.gnani.ai> | no — but the sponsor track | Gnani Vachana ASR, first in the chain |
| `GROQ_API_KEY` | <https://console.groq.com/keys> | no | Whisper large-v3, the fallback ASR |

Keys are read server-side only. Never put one in a frontend file. At least one ASR key
must be present; `/api/health` reports `ready: false` when neither is.

Signup path and the credits story for the Gnani key: [`PARTNERS.md`](PARTNERS.md#get-the-key-two-minutes).
`python backend/verify_partners.py` proves the chain without needing any key at all.

### 4. Partner wiring

The Gnani adapter is optional and lives in `backend/providers.py`. A key enables it; the
adapter failing moves the request to Whisper instead of failing it.

```
audio ─┬─> Gnani Vachana (prisma-v3.0, codemix)   ~ Indic-native, Odia via indic-auto
       └─> Groq Whisper (large-v3)                ~ default, 30 s+ clips, silence gate
                │
text ───────────┴─> Gemini (model ladder, 3 retries each)
```

- **Order** is `ASR_PROVIDERS` (`gnani,groq` by default). Remove a name to skip it.
- **Gnani** takes clips up to 30 s; anything longer is routed to Whisper without a wasted call.
  It speaks `hi`, `en`, `bn`, `gu`, `kn`, `ml`, `mr`, `pa`, `ta`, `te`; every other code —
  including Odia — goes out as `language_code=indic-auto` and Prisma identifies the language.
  `format=codemix` keeps English words in Latin script, which is what the parser wants.
- **Fallback is per provider, not per request.** A 429, a dead key, a 30 s overrun or an empty
  transcript all move on to the next provider with the same bytes.
- **Which provider answered is in the response** — `{"text": …, "asr": "gnani"}` on
  `/api/transcribe`, `{"asr": …, "parser": …}` on `/api/process`, `{"parser": …}` on `/api/parse`.
- **Nothing is stubbed.** With no Gnani key the app behaves exactly as before: Whisper in,
  Gemini out.

#### Judge's 30 seconds

```powershell
python backend/verify_partners.py        # 15 checks, network faked, no keys needed
curl.exe -s http://127.0.0.1:8000/api/health
```

```json
{"status":"live","ready":true,
 "providers":{"asr":["gnani","groq"],"parser":["gemini"]}}
```

Every result in the UI also carries a chip with the provider that answered that request
(`Speech · Gnani Vachana   ·   Parse · Gemini`), and the footer prints what the backend has
wired. Full track-by-track map, with file references and the honest limits:
[`PARTNERS.md`](PARTNERS.md).

## API reference

| method | path | input | output |
|---|---|---|---|
| `GET` | `/api/health` | — | `{"status": "live", "ready": true}` |
| `GET` | `/api/` | — | same as health |
| `POST` | `/api/transcribe` | multipart `file`, optional `lang` | `{"text": "…", "transcript": "…", "asr": "gnani"}` |
| `POST` | `/api/parse` | form `text` (≤ 4000 chars) | `{"stock_in": [...], "sold": [...], "unknown": [...], "parser": "gemini"}` |
| `POST` | `/api/process` | multipart `file`, optional `lang` | `{"transcript": "…", "parsed": { ... }, "asr": "…", "parser": "…"}` |

`lang` is a UI/ASR code (`en`, `hi`, `or`, …). Omit it and the provider auto-detects. `/api/process`
and `/api/transcribe` answer `422` when the clip holds no speech — Whisper's own
`no_speech_prob` and `avg_logprob` scores filter hallucinated lines before they reach Gemini.

Parsed shape:

```json
{
  "stock_in": [{ "item": "chawal", "qty": 5, "unit": "kg" }],
  "sold":     [{ "item": "biscuit", "qty": 2 }],
  "unknown":  ["jo samajh nahi aaya"]
}
```

Errors are explicit, never a blank result: `400` unsupported extension, empty file or unknown
`lang`, `413` over 10 MB or over 4000 characters, `422` missing field or no speech in the clip,
`429` rate limited (`Retry-After`), `502` upstream failure, `503` every Gemini model busy,
`504` upstream timeout.

Accepted audio: `.wav .mp3 .webm .m4a .ogg .mpeg .mp4`, 10 MB maximum.

## How the pipeline behaves under stress

- **Uploads** stream to disk in 1 MB chunks and are rejected mid-stream past 10 MB; the stored
  name is `uuid4().hex + extension`, so a client filename can never escape `uploads/`.
- **Cleanup** is a `try/finally: unlink` on both upload routes — a failure downstream still
  removes the file.
- **Threading**: the upload routes are sync `def`, so `requests.post` and the Gemini backoff
  sleeps run in FastAPI's threadpool. A 13.9 s transcription in flight leaves `/api/health`
  answering in 2-24 ms.
- **Gemini ladder**: `gemini-3.5-flash` → `gemini-3.6-flash` → `gemini-flash-latest`, three
  attempts each with exponential backoff + jitter on 429/5xx, immediate walk on 404.
- **Prompt discipline**: `temperature: 0`, `responseMimeType: application/json`, and the
  transcript delimited inside `<<< >>>` and declared data-only, so a hostile voice note cannot
  rewrite the output format.
- **Rate limit**: 12 POSTs per minute per client (first `X-Forwarded-For` hop), sliding window,
  `429` with `Retry-After`. GET probes stay free.

## Configuration

`backend/.env`:

| variable | default | meaning |
|---|---|---|
| `GEMINI_API_KEY` | — | required — parser |
| `GNANI_API_KEY` | — | optional — Vachana ASR, first in chain |
| `GNANI_MODEL` | `prisma-v3.0` | Vachana model |
| `ASR_PROVIDERS` | `gnani,groq` | ASR order; unconfigured names are skipped |
| `GROQ_API_KEY` | — | Whisper key — one ASR key required |
| `GROQ_TRANSCRIBE_MODEL` | `whisper-large-v3` | STT model |
| `GEMINI_MODEL` | `gemini-3.5-flash` | primary parser |
| `GEMINI_FALLBACK_MODELS` | `gemini-3.6-flash,gemini-3.5-flash,gemini-flash-latest` | ladder |
| `GEMINI_ATTEMPTS` | `3` | attempts per model |
| `GEMINI_TIMEOUT` | `30` | seconds per call |
| `ALLOWED_ORIGINS` | `*` | comma-separated CORS allowlist |
| `RATE_LIMIT_PER_MIN` | `12` | POSTs per client per minute |

## Deployment notes

- **Live API: <https://kiranamind.onrender.com>** — `/docs` for Swagger, `/api/health` for the
  provider chain. Free plan sleeps after 15 minutes idle; the first request after that takes
  about a minute.
- The frontend deploys as a static site: root directory `frontend`, no build step, publish `.`.
  `render.yaml` at the repo root carries the API service; the static block is commented in it.
- **Render / Railway** both run the backend as-is: start command `uvicorn app:app --host 0.0.0.0 --port $PORT`.
- Set `ALLOWED_ORIGINS` to the deployed frontend origin — leaving `*` lets any site spend your quota.
- The frontend is static; host it anywhere, but update **both** the `api-base-url` meta tag and
  the CSP `connect-src` to the deployed backend URL.
- `uploads/` is disposable: files exist for the length of one request.

## Security & privacy

- Audio is deleted after transcription; only the transcript is stored, and only on the device.
- No account, no cookies, no server-side session — nothing to log into, and no CSRF surface.
- API keys stay server-side; `.env` is gitignored, `.env.example` carries placeholders.
- Uploads are extension-gated, size-capped, uuid-named, and unlinked.
- The frontend ships a Content-Security-Policy pinning scripts to its own origin and fetches to
  the backend only; every rendered value passes through HTML escaping.
- CORS is an explicit allowlist; POST routes are rate limited.

## Known gaps

Said plainly, because a judge will find them anyway:

- **Odia is the weakest link — and only until a Gnani key is set.** `/api/transcribe` and
  `/api/process` take an optional `lang` form field (`en`, `hi`, …). Odia is a UI language but is
  not in Whisper's vocabulary, so on the Whisper path `or` degrades to auto-detect instead of
  failing; an unknown code answers `400`. With `GNANI_API_KEY` present, Odia rides
  `language_code=indic-auto` on Vachana, which does transcribe it. The parser prompt is still
  Hindi/Hinglish — an Odia-script transcript is the remaining weak point.
- **No server database.** The ledger is per-browser IndexedDB, with JSON export/import for
  continuity. Multi-device needs Postgres plus accounts.
- **No automated test suite.** What exists is a probe harness run against the live stack for
  upload bounds, rate limits, CORS preflight, language routing, the silence gate and concurrency.
- **No accuracy benchmark.** No labelled clip set yet, so no WER number is quoted. That is
  exactly why the review gate exists.
- **Rate limiting is in-process**, so it resets on redeploy and is per-worker. Redis before
  multi-instance.
- The dashboard shows **movement, not stock on hand** — there is no starting-inventory input,
  so an on-hand figure would be invented.
- **Status strings are English-only.** The static DOM and the dashboard translate; the live
  status line (errors, "Processing…") does not yet have `hi`/`or` entries.

## Roadmap

1. Translate the live status strings, then a 50-clip Odia/Bengali clip set for the parser.
2. Postgres + accounts for multi-device sync.
3. WhatsApp Business API — the note never leaves the chat.
4. Daily voice summary at shop close.
5. 50-clip labelled benchmark for WER and parse accuracy.

## Stack

- **Backend:** Python 3.11+ (tested on 3.14), FastAPI 0.141, Uvicorn 0.53, python-multipart,
  requests, python-dotenv
- **AI:** Groq Whisper large-v3, Google Gemini 3.5-flash
- **Frontend:** HTML5, CSS3, vanilla ES2022, IndexedDB, MediaRecorder, daisyUI utilities via CDN
- **No build step, no framework, no bundler** — deliberate, for a shopkeeper's mid-range phone

## Team

- Nalinikanta Pani — backend pipeline, upload hardening, deployment
- FILL — frontend lead: dashboard, review flow, i18n

---

*Built at HackOdisha 6.0. Audio never leaves the request; the ledger never leaves the shop.*
