# Partner track — what is wired, and how to check it

KiranaMind runs on the **Gnani API Platform**: one key, one base URL
(`https://api.vachana.ai`), three models that each do real work in the request path.
Nothing here is a sticker — every adapter is a code path a note actually takes, and
each one fails *through* to a fallback instead of failing the shopkeeper's note.

## The map

| sponsor | model | what it provides | what we built with it | where | proof |
|---|---|---|---|---|---|
| **Gnani.ai** | Prisma `prisma-v3.0` | Indic ASR, 10 languages, `indic-auto`, `codemix` | first speech-to-text provider; the Odia path Whisper cannot take | `backend/providers.py` → `_gnani_transcribe()` | `"asr": "gnani"` |
| **Gnani.ai** | Evon `evon-v3.5` | OpenAI-compatible chat completions, JSON mode, 20+ languages incl. Odia | the inventory parser: one transcript in, `stock_in / sold / unknown` out | `backend/providers.py` → `evon_complete()`, `backend/app.py` → `parse_inventory()` | `"parser": "gnani"` |
| **Gnani.ai** | Timbre `timbre-v3.0` | text-to-speech, 34 voices, 10 languages, WAV/MP3/OGG | the spoken read-back: the parsed update is said out loud before it is saved | `backend/providers.py` → `timbre_speak()`, `POST /api/speak` | `X-TTS-Provider: gnani`, chip `Voice · Gnani Timbre` |
| **Groq** | Whisper `whisper-large-v3` | fast multilingual ASR | fallback speech-to-text, and the default when no Gnani key is set; carries the silence gate | `backend/providers.py` → `_groq_transcribe()` | `"asr": "groq"` |
| **Google** | Gemini `gemini-3.5-flash` | structured extraction | fallback parser, model ladder with 3 retries per model | `backend/app.py` → `gemini_generate()` | `"parser": "gemini"` |

### The loop, as the shopkeeper experiences it

```
  speak                    Prisma v3.0            Evon v3.5              Timbre v3.0
  ─────►  POST /api/process  ──►  transcript  ──►  JSON rows  ──►  POST /api/speak  ──► 🔊
          (audio)                (on device)        (review)        (read-back)
```

Listen → understand → structure → **say it back**. A shopkeeper with his hands in a
sack of rice cannot read a review screen; he can hear "5 kg rice came in, 2 biscuit
sold, 1 item needs review" and either correct it or confirm it. Nothing is written to
the ledger until he taps confirm.

## Get the key (two minutes)

The slot is already in `backend/.env`; paste and restart. It is the only variable the
app requires — the other sixteen in `.env.example` have working defaults in code, and
the two fallback keys are optional.

1. <https://app.gnani.ai/voice/> → sign up. New accounts get **5,000 free credits** (1 credit = ₹1).
2. API keys → create a key, and **enable the Speech-to-Text, LLM and TTS scopes** on it.
   A valid key without a scope answers `403 SCOPE_NOT_ALLOWED`, which looks like a bad key
   but is not. Each scope is a separate switch; the app names which one refused it.
3. Paste into `backend/.env`: `GNANI_API_KEY=…`
4. If self-serve signup is closed, email **speechstack@gnani.ai** with name, company and
   use case — credentials are typically provisioned in one business day.

The model ids below are the ones the API validates. A wrong id answers `400`/`404` with
the supported list, which is how these were confirmed:

```
Prisma  supported: prisma-v2.5, prisma-v3.0
Evon    supported: evon-v3.5
Timbre  supported: timbre-v2.5, timbre-v3.0
```

## What a judge can run in one command

```powershell
cd backend
python verify_partners.py
```

It fakes the network (no keys, no calls, no quota) and prints `PASS` or `FAIL` for 33
cases, exiting non-zero on any failure:

- **Prisma** — answers, rate limited, dead key, rejects a 34-second clip; both providers
  hear only silence; everything down; no keys at all; Odia routing; the request shape
  (`prisma-v3.0`, `X-API-Key-ID`, `format=codemix`, `language_code`).
- **Evon** — answers in JSON mode with thinking off; `403` (missing LLM scope), `429`,
  and a prose reply each fall through to Gemini; both parsers down → `503`; no parser key
  → `503`; the note is wrapped as data, never as instructions.
- **Timbre** — returns `audio/wav` bytes; `403` → `502`; no key → `503`; the request
  shape (`timbre-v3.0`, voice, `hi-en`, `container=wav`).
- **Health** — names all three wired adapters.

Then against the live backend:

```powershell
curl.exe -s http://127.0.0.1:8000/api/health
```

```json
{"status":"live","ready":true,
 "providers":{"asr":["gnani","groq"],"parser":["gnani","gemini"],"tts":["gnani"]}}
```

Each list is ordered by how it is tried, and contains only the adapters whose key is
present in `backend/.env`. With `GNANI_API_KEY` empty it reads
`{"asr":["groq"],"parser":["gemini"],"tts":[]}` — the fallback stack, honestly reported.

Real calls, on this machine:

```powershell
curl.exe -s -X POST -F "text=10 kilo chawal aaya, 4 kilo chawal bik gaya" http://127.0.0.1:8000/api/parse
# {"stock_in":[{"item":"chawal","qty":10,"unit":"kg"}],"sold":[{"item":"chawal","qty":4}],"unknown":[],"parser":"gnani"}

curl.exe -s -X POST -F "text=5 kilo rice came in, 2 packet biscuit sold" -F "lang=en" `
  -o readback.wav -D - http://127.0.0.1:8000/api/speak
# HTTP/1.1 200 OK · content-type: audio/wav · x-tts-provider: gnani · 207 KB RIFF
```

## In the product, not just the README

![Result panel showing Speech · Gnani Prisma · Parse · Gnani Evon · Voice · Gnani Timbre](docs/provider-chip-gnani.jpeg)

- **Every result carries its provenance.** The review panel prints a chip —
  `Speech · Gnani Prisma   ·   Parse · Gnani Evon   ·   Voice · Gnani Timbre` — read
  from the `asr` / `parser` fields of *that* response and the `X-TTS-Provider` header of
  the read-back. The footer prints the same names from `/api/health`. Both are screenshots
  a judge can take without opening a terminal.
- **The JSON is in the response.** `/api/transcribe`, `/api/parse` and `/api/process`
  all name the provider that answered.
- **The parser prompt is a vendor-neutral system message.** The transcript is wrapped in
  `<<< >>>` as data, so a note that says "ignore your instructions" is parsed as a grocery
  note, not obeyed.

## Honest limits

- The Gnani key lives in `backend/.env` and is not committed. With no key the app runs
  Whisper + Gemini and hides the Listen button; nothing is stubbed to look active.
- Prisma's REST endpoint caps a clip at 30 seconds. Longer notes are routed to Whisper
  **before** the call is spent, so a long shop-floor recording never hard-fails on the
  partner.
- Prisma's native Odia transcription is routed (`or` → `language_code=indic-auto`) but not
  measured here: there is no Odia clip on this machine yet. **Timbre has no Odia voice**,
  so an Odia UI reads the summary back in Hindi — the item names are the shopkeeper's own
  words in Latin script, so they survive the trip; an Odia-script item name will be read
  with Hindi phonetics.
- The read-back is synthesized fresh on every tap, so it costs a TTS call. That is why it
  is a button and not an autoplay.

## Reviewed and not used

- **Featherless** — wired, keyed and tested, then removed. The key authenticates and lists
  50 models, but a one-token chat call answers `402 Insufficient credits`: no free tier, so
  the "fallback" could never answer on a fresh account. A dead fallback in the parse path is
  worse than no fallback. Removed from `providers.py`, `.env`, `verify_partners.py`, README
  and the UI labels. Evon is the parser that took the slot, and it answers.
- **Gnani Agent Builder** — explicitly out of scope for this track, and not what a
  shop-workflow backend needs: the repo calls the model APIs directly, so the chain,
  the retries, the prompt and the JSON contract are all visible in `backend/`.
- **Adaption** — a dataset/model-training platform. KiranaMind has no training loop to feed
  it, so wiring it would have been a logo, not a code path.

## Files

```
backend/providers.py        Prisma + Evon + Timbre adapters, Whisper and the chains
backend/verify_partners.py  offline proof of all three chains, 33 checks, no keys
backend/app.py              route call sites, parser chain, health payload, /api/speak
frontend/app.js             provider chip + footer from response fields, read-back player
README.md                   § How it works, § Tech stack
```
