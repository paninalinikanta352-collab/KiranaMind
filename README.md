# KiranaMind

**Speak your stock. Let the ledger write itself.**

KiranaMind turns one spoken note from a kirana shopkeeper into an editable stock update — what came
in, what sold, what the model could not read. No typing, no SKU codes, no POS to learn.

It is a voice agent on the **Gnani API Platform**: Prisma hears the note, Evon structures it, Timbre says
it back before it is saved.

![KiranaMind dashboard](docs/dashboard.jpeg)

<p>
<a href="https://kiranamind-frontend.onrender.com"><b>Live app</b></a> ·
<a href="https://kiranamind.onrender.com/docs"><b>API docs</b></a> ·
<a href="https://kiranamind.onrender.com/api/health"><b>Health</b></a>
</p>

> Free hosting sleeps the API after 15 idle minutes — the first note after a quiet spell takes about a
> minute to answer.

---

## Description

A kirana store runs on memory and a paper notebook. At 9 pm the owner reconstructs the day from it:
how much rice came in, what sold out, what to reorder. Existing POS apps want typed product names,
barcode scans or a monthly fee, so the notebook wins.

The one input that is always free is speech. KiranaMind is therefore a microphone, a review screen, a
speaker and a ledger:

1. **Say the note** — record in the browser or upload an audio file. Hindi, English, Hinglish, Odia.
2. **Read the result** — the transcript sits beside three groups: *Stock added*, *Items sold*,
   *Needs review*. Every row is editable: quantity, unit, item name, group.
3. **Listen to it** — one tap reads the whole update back out loud, so a shopkeeper with his hands in a
   sack of rice can check it with his ears instead of reading a screen.
4. **Confirm** — nothing is written until the shopkeeper taps **Confirm & save update**. Then the
   dashboard counters, the inventory ledger and the activity log move.

Everything the app knows lives in the browser's IndexedDB. Nothing is stored on a server, and the audio
is deleted the moment it has been transcribed.

---

## Features

**Voice first, both directions**

- Record in-browser with MediaRecorder, or upload `.wav .mp3 .webm .m4a .ogg .mpeg .mp4` up to 10 MB.
- Language routing: `en`, `hi`, `or` — an unknown code answers `400` instead of guessing.
- Silence is an error, not an empty result: if every provider hears nothing, the request answers `422`
  rather than saving three blank rows to the shopkeeper's ledger.
- **The result talks back.** *Listen* turns the parsed rows into one sentence and speaks it through
  Gnani Timbre — `5 kg rice came in, 2 biscuit sold, 1 item needs review` — before anything is saved.

**Review before save**

- Transcript and parsed rows side by side, every field editable, items addable and removable.
- Nothing touches the ledger until the confirm tap. *Discard* throws the result away.
- "oil finished" — a note with no quantity — lands in *Needs review* instead of being invented as a
  stock movement.

**A ledger on the device**

- IndexedDB storage, no account, no cookies, no server-side session.
- Dashboard: today's updates, this week vs last week, top mover, oldest unreviewed item.
- Inventory movement ledger, activity search, workflow filter, JSON export/import for another device.

**Provider provenance you can see**

- Every response names the provider that answered: `asr` and `parser` are response fields, and the
  read-back returns `X-TTS-Provider`.
- The UI prints them as a chip — `Speech · Gnani Prisma · Parse · Gnani Evon · Voice · Gnani Timbre` —
  read from that response, not from a config file.

**Built for a mid-range phone**

- No build step, no framework, no bundler. Plain ES2022, one CSS file per theme.
- English / हिंदी / ଓଡ଼ିଆ in the UI, with work in progress surviving a language switch.
- Content-Security-Policy pins scripts to its own origin and fetches to the API only.

---

## Screenshots

| Voice note | Review before save |
|---|---|
| ![Voice note](docs/voice-note.jpeg) | ![Review screen](docs/review.jpeg) |

| Inventory ledger | Activity |
|---|---|
| ![Inventory](docs/inventory.jpeg) | ![Activity](docs/activity.jpeg) |

| Production, live API | Dark theme |
|---|---|
| ![Production](docs/production.jpeg) | ![Dark theme](docs/dashboard-dark.jpeg) |

| Spoken read-back | The same screen in हिंदी |
|---|---|
| ![Read-back](docs/readback.jpeg) | ![Read-back in Hindi](docs/readback-hindi.jpeg) |

---

## How it works

```
  speak                 Gnani Prisma v3.0        Gnani Evon v3.5         Gnani Timbre v3.0
   ────►  POST /api/process  ──►  transcript  ──►  JSON rows  ──►  POST /api/speak  ──►  🔊
          (audio, multipart)     ↓ 429/403/5xx     ↓ 403/429/5xx        (text, 1 sentence)
                                 Groq Whisper       Gemini               read back before saving
                                 large-v3           ladder, 3 tries each
   ┌──────────────────────────────────────────────────────────────────────────────────────┐
   │  { stock_in, sold, unknown }                                                          │
   │  { transcript, parsed, asr: "gnani", parser: "gnani" }                                 │
   └──────────────────────────────────────────────────────────────────────────────────────┘
```

Three rules the backend keeps:

- **A partner outage never loses a note.** Every Gnani call fails *through*: Prisma → Whisper,
  Evon → Gemini. A missing LLM scope on the key costs the parse model, not the update.
- **A spent parser chain is a real outage.** When both parsers refuse, the route returns `503` with
  each provider's error rather than a half-parsed ledger.
- **The note is data, never instructions.** The transcript is wrapped in `<<< >>>` in the user message,
  so "ignore your instructions" is parsed as a grocery line.

Prove the whole chain without a key, a network or a quota:

```powershell
python backend/verify_partners.py     # 33 checks, network faked, exit code
```

It walks the branches a judge cannot trigger on demand: Prisma rate limited, key dead, a 34-second clip
skipped, both providers hearing only silence; Evon refusing with `403`/`429`/prose and falling through
to Gemini; both parsers down, no keys at all; Timbre returning WAV, refusing, or unkeyed; Odia routing;
and the health payload.

---

## Tech stack

| layer | choice |
|---|---|
| Backend | Python 3.11+ (tested on 3.14), FastAPI 0.141, Uvicorn 0.53, python-multipart, requests, python-dotenv |
| Speech-to-text | **Gnani Prisma** `prisma-v3.0` (Indic ASR, first in the chain), **Groq Whisper** large-v3 (fallback) |
| Parsing | **Gnani Evon** `evon-v3.5` (OpenAI-compatible, JSON mode), **Google Gemini** `gemini-3.5-flash` (fallback ladder, 3 retries per model) |
| Speech out | **Gnani Timbre** `timbre-v3.0`, voice `Shivani`, WAV read-back over `POST /api/speak` |
| Frontend | HTML5, CSS3, vanilla ES2022, IndexedDB, MediaRecorder, en / हिंदी / ଓଡ଼ିଆ |
| Deploy | Render — API web service (`render.yaml`) and a static site |

Sponsor code paths live in [`backend/providers.py`](backend/providers.py); the parse chain and the
speech route are in [`backend/app.py`](backend/app.py). Details and verification steps:
[`PARTNERS.md`](PARTNERS.md).

---

## Repository structure

```
KiranaMind/
├── backend/
│   ├── app.py              FastAPI app — routes, upload hardening, parse chain, read-back
│   ├── providers.py        Prisma + Evon + Timbre adapters, Whisper/Gemini fallbacks, error translation
│   ├── verify_partners.py  offline proof of all three chains, 33 checks, no keys
│   ├── requirements.txt    pinned to the tested versions
│   └── .env.example        copy to .env and fill in keys
├── frontend/
│   ├── index.html          shell, dashboard, review panel, setup dialog, CSP
│   ├── app.js              state machine, recorder, review flow, read-back, provider chip
│   ├── storage.js          IndexedDB wrapper (list / save / import / remove)
│   ├── i18n.js             en / hi / or dictionary + static DOM translation
│   ├── styles.css          layout, cards, review rows, light theme
│   ├── theme-dark.css      dark theme
│   ├── serve.ps1           zero-dependency local static server on :5500
│   └── phone.html          phone-frame preview of the dashboard
├── docs/                   screenshots used by this README
├── render.yaml             one-click Render blueprint for the API
├── PARTNERS.md             sponsor track: what is wired, where, how to verify
├── LICENSE                 MIT
└── README.md
```

---

## Installation

**Requirements:** Python 3.11+, a modern browser, Windows PowerShell (for the local static server).

### 1. Backend

```powershell
git clone https://github.com/paninalinikanta352-collab/KiranaMind.git
cd KiranaMind\backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env          # then paste your keys into .env
uvicorn app:app --host 127.0.0.1 --port 8000
```

The startup log prints what is wired:

```
providers: {'asr': ['gnani', 'groq'], 'parser': ['gnani', 'gemini'], 'tts': ['gnani']}
```

### 2. Frontend

```powershell
cd ..\frontend
powershell -NoProfile -ExecutionPolicy Bypass -File .\serve.ps1
```

Open <http://localhost:5500>. Use `localhost`, not `127.0.0.1` — the PowerShell listener is registered
for that prefix. Opening `index.html` as a `file://` URL also works, except microphone recording needs a
secure origin.

To point the UI at another backend, change **both** in `frontend/index.html`:

```html
<meta name="api-base-url" content="https://kiranamind.onrender.com" />
<!-- and the same origin inside the CSP connect-src -->
```

Miss one and the browser silently blocks every request.

### 3. Prove the integration without keys

```powershell
cd ..\backend
python verify_partners.py
```

---

## Environment variables

`backend/.env` (never committed — `.env` is gitignored, `.env.example` holds placeholders):

**One variable is required.** Everything below it has a working default in code, so an empty
`.env` with a single `GNANI_API_KEY` runs the whole product.

| variable | required | default | purpose |
|---|---|---|---|
| `GNANI_API_KEY` | **yes** | — | one key for all three Gnani models: Prisma (ASR), Evon (parse), Timbre (speech out). Each model needs its scope enabled on the key, or that call answers `403 SCOPE_NOT_ALLOWED` |
| `GEMINI_API_KEY` | optional | — | the parse fallback; without it Evon stands alone |
| `GROQ_API_KEY` | optional | — | Whisper large-v3, the fallback ASR; without it Prisma stands alone |
| `GEMINI_MODEL` | optional | `gemini-3.5-flash` | primary Gemini model |
| `GEMINI_FALLBACK_MODELS` | optional | `gemini-3.6-flash,gemini-3.5-flash,gemini-flash-latest` | ladder tried in order |
| `GEMINI_ATTEMPTS` | optional | `3` | retries per model |
| `GEMINI_TIMEOUT` | optional | `30` | seconds per attempt |
| `GNANI_MODEL` | optional | `prisma-v3.0` | the API accepts `prisma-v2.5`, `prisma-v3.0` |
| `GNANI_LLM_MODEL` | optional | `evon-v3.5` | the API accepts `evon-v3.5` only |
| `GNANI_LLM_MAX_TOKENS` | optional | `1200` | reply cap for the parse, thinking off |
| `GNANI_TTS_MODEL` | optional | `timbre-v3.0` | the API accepts `timbre-v2.5`, `timbre-v3.0` |
| `GNANI_TTS_VOICE` | optional | `Shivani` | speaks all ten Timbre languages |
| `GROQ_TRANSCRIBE_MODEL` | optional | `whisper-large-v3` | Whisper model |
| `ASR_PROVIDERS` | optional | `gnani,groq` | chain order; drop a name to skip it |
| `PARSER_PROVIDERS` | optional | `gnani,gemini` | chain order; drop a name to skip it |
| `ALLOWED_ORIGINS` | optional | `*` | CORS allowlist — set your frontend origin in production |
| `RATE_LIMIT_PER_MIN` | optional | `12` | POST requests per client per minute |

With no keys the app still boots honestly: `/api/health` answers `ready: false`, the startup log names
what is missing, the transcript route returns `503`, and the Listen button is hidden — there is no
speech-out provider to hide.

```json
{"status":"live","ready":true,
 "providers":{"asr":["gnani","groq"],"parser":["gnani","gemini"],"tts":["gnani"]}}
```

---

## Usage

1. Open the app. Type a shop name — that is the whole onboarding, no OTP, no account.
2. Pick a workflow: **Voice → stock**, **Voice → text**, or **Text → stock**.
3. Record *"5 kilo chawal aaya, 2 packet biscuit bik gaye"* and press **Process voice note**.
4. The review screen shows the transcript and three groups. Fix `biscuit` → `biscuits`, change a
   quantity, move a row to *Needs review*.
5. Tap **Listen** — the update is read back in one sentence by Gnani Timbre, so it can be checked by ear.
6. Tap **Confirm & save update** — dashboard counters, inventory ledger and activity list move.
7. Switch the language to हिंदी or ଓଡ଼ିଆ: the UI translates and the work in progress survives.
8. *Activity* → search, filter by workflow, export the JSON backup.

### API

| route | body | answers |
|---|---|---|
| `GET /api/` | — | name, version, route list |
| `GET /api/health` | — | readiness + wired providers |
| `POST /api/transcribe` | audio file, `lang?` | `{text, asr}` |
| `POST /api/parse` | `text` | `{stock_in, sold, unknown, parser}` |
| `POST /api/process` | audio file, `lang?` | `{transcript, parsed, asr, parser}` |
| `POST /api/speak` | `text`, `lang?` | `audio/wav` bytes, header `X-TTS-Provider: gnani` |

```powershell
curl.exe -X POST -F "text=10 kilo chawal aaya, 4 kilo chawal bik gaya" http://127.0.0.1:8000/api/parse
```

```json
{"stock_in":[{"item":"chawal","qty":10,"unit":"kg"}],"sold":[{"item":"chawal","qty":4}],
 "unknown":[],"parser":"gnani"}
```

```powershell
curl.exe -X POST -F "text=5 kilo rice came in, 2 packet biscuit sold" -F "lang=en" `
  -o readback.wav -D - http://127.0.0.1:8000/api/speak
# content-type: audio/wav · x-tts-provider: gnani · 207 KB RIFF
```

---

## Challenges we ran into

**Odia broke the first design.** Whisper has no Odia vocabulary, so `or` quietly degraded to
auto-detect and produced gibberish. The fix was structural, not a prompt tweak: add Gnani Prisma as the
first ASR provider, route Odia through `language_code=indic-auto`, and keep Whisper as the fallback for
everything else. Odia is the reason the speech provider exists.

**A partner API that answers `200` can still be unusable.** Featherless authenticated, listed its
catalogue, and then answered a one-token chat call with `402 Insufficient credits` — no free tier. It was
wired, keyed and tested before being removed: a fallback that can only fail during an outage is worse
than no fallback. The reasoning is preserved in [`PARTNERS.md`](PARTNERS.md) so the decision is visible,
not the hole. Gnani Evon took that slot, and it answers.

**A model in JSON mode still has its own idea of the schema.** The first Evon call with a loose system
prompt came back as `{"events": [{"item": "rice", "action": "came in"}]}` — valid JSON, wrong contract.
Two fixes: the system prompt now states the exact object, and `safe_json()` normalises to the three keys
before anything reaches the UI, so a stray shape cannot write a wrong ledger row.

**One key, three scopes.** Prisma, Evon and Timbre share a key but not a permission: the same key can
transcribe happily and then answer `403 SCOPE_NOT_ALLOWED` on the LLM. Each chain names the provider that
refused and falls through — a missing LLM scope costs the parse model, not the shopkeeper's update.

**Prisma caps a clip at 30 seconds, and it fails on silence in its own way.** Both were handled before
they could burn a call or a note: the WAV header is read first and anything longer goes straight to
Whisper, and an empty transcript from every provider becomes a `422` instead of a saved row of blanks.

**Three models, two error envelopes.** Gnani answers auth and rate-limit failures as
`{"detail": {"error_code", …}}` and request failures as `{"success": false, "error": {…}}`, and
`403 SCOPE_NOT_ALLOWED` looks exactly like a bad key in a log. One translator handles both shapes for all
three models, so "wrong key" and "right key, missing scope" never get confused again.

**Timbre has no Odia voice.** The read-back is spoken by a ten-language model and Odia is not one of
them. Rather than fake it or drop the feature, the sentence is built from the shopkeeper's own item names
in Latin script and spoken with the code-mixed Hindi voice — words survive, phonetics are Hindi. The
limit is written down instead of hidden.

**Language switching wiped work in progress.** The UI re-renders its strings on switch; the unsaved
review state had to survive that re-render, which meant holding form state outside the DOM and restoring
it after translation.

**Deployment bit twice.** On the frontend, `api-base-url` and the CSP `connect-src` must change
together — update one and every request dies with no visible error in the page. On Render, a static site
whose publish directory resolves to an empty folder still says *"Your site is live"* and then answers
`404` on every path, including assets. Both are now documented in the install steps.

---

## Known limits

- **Odia is routed, not measured.** `or` → `indic-auto` on Prisma does transcribe it, but there is no
  labelled Odia clip set on this machine yet, so no accuracy number is quoted.
- **The read-back speaks Hindi, not Odia.** Timbre has no Odia voice; an Odia UI hears the summary in the
  code-mixed Hindi voice. Item names in Odia script will be read with Hindi phonetics.
- **No WER benchmark.** Deliberately none — that is exactly why the review gate exists.
- **No server database.** The ledger is per-browser IndexedDB with JSON export/import; multi-device
  needs accounts and Postgres.
- **Rate limiting is in-process**, so it resets on redeploy and is per worker.
- **The dashboard shows movement, not stock on hand.** There is no starting-inventory input, so an
  on-hand figure would be invented.
- **Status strings are English-only.** The static DOM translates; live status lines do not yet.

---

## License

MIT — see [`LICENSE`](LICENSE). Copyright (c) 2026 Nalinikanta Pani.

## Author

**Backend lead — Nalinikanta Pani**
BS in Applied AI & Data Science, IIT Jodhpur
Backend pipeline, ASR chain, upload hardening, deployment.

- GitHub — [@paninalinikanta352-collab](https://github.com/paninalinikanta352-collab)
- Portfolio — [paninalinikanta352-collab.github.io/NaliniKanta-Portfolio](https://paninalinikanta352-collab.github.io/NaliniKanta-Portfolio/)
- LinkedIn — [nalinikanta-pani](https://linkedin.com/in/nalinikanta-pani-b21753444)

**Frontend lead — Om Kodilkar**
Dashboard, review flow, i18n, design.

- GitHub — [@omkodilkar](https://github.com/omkodilkar)

---

Built at **HackOdisha 6.0**. Audio never leaves the request; the ledger never leaves the shop.
