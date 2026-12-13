# Partner track — what is wired, and how to check it

KiranaMind uses sponsor infrastructure where it does real work. Nothing here is a
sticker: the adapter is a code path the request actually takes, and it fails *through*
to Whisper instead of failing the shopkeeper's note.

## The map

| sponsor | what it provides | what we built with it | where | proof |
|---|---|---|---|---|
| **Gnani.ai** — Vachana | Indic ASR (10 languages, `indic-auto`, `codemix`) | first speech-to-text provider; the Odia path Whisper cannot take | `backend/providers.py` → `_gnani_transcribe()` | `POST /api/transcribe` answers `"asr": "gnani"` |
| **Groq** — Whisper large-v3 | fast multilingual ASR | fallback provider, and the default when no Gnani key is set; carries the silence gate | `backend/providers.py` → `_groq_transcribe()` | `"asr": "groq"` in the same response |
| **Google** — Gemini | structured extraction | inventory parser, model ladder with 3 retries per model | `backend/app.py` → `parse_inventory()` | `"parser": "gemini"` |

## Get the key (two minutes)

The slot is already in `backend/.env`; paste and restart.

1. <https://app.gnani.ai/voice/> → sign up. New accounts get **5,000 free credits** (1 credit = ₹1).
2. API keys → create a key, and **enable the Speech-to-Text scope** on it. A valid key without
   that scope answers `403 SCOPE_NOT_ALLOWED`, which looks like a bad key but is not.
3. Paste into `backend/.env`: `GNANI_API_KEY=…`
4. If self-serve signup is closed, email **speechstack@gnani.ai** with name, company and use
   case — credentials are typically provisioned in one business day.

## What a judge can run in one command

```powershell
cd backend
python verify_partners.py
```

It fakes the network (no keys, no calls, no quota) and walks every branch: Gnani answers,
Gnani is rate limited, Gnani key is dead, Gnani rejects a 34-second clip, both providers
hear only silence, everything is down, no keys at all, Odia routing, and the health payload.
Each case prints `PASS` or `FAIL` and the process exits non-zero on any failure.

Then against the live backend:

```powershell
curl.exe -s http://127.0.0.1:8000/api/health
```

```json
{"status":"live","ready":true,
 "providers":{"asr":["gnani","groq"],"parser":["gemini"]}}
```

`providers.asr` lists only the adapters whose key is present in `backend/.env`, in the
order they are tried. With `GNANI_API_KEY` empty it reads `{"asr":["groq"]}` — the fallback
stack, honestly reported.

## In the product, not just the README

![Result panel showing Speech · Gnani Vachana · Parse · Gemini](docs/provider-chip-gnani.png)

- **Every result carries its provenance.** The review panel prints a chip —
  `Speech · Gnani Vachana   ·   Parse · Gemini` — read from the `asr` / `parser`
  fields of *that* response. The footer prints the same names from `/api/health`.
  Both are screenshots a judge can take without opening a terminal.
- **The JSON is in the response.** `/api/transcribe`, `/api/parse` and
  `/api/process` all name the provider that answered.

## Honest limits

- The Gnani key lives in `backend/.env` and is not committed. With no key the app runs
  Whisper + Gemini; nothing is stubbed to look active.
- Vachana's REST endpoint caps a clip at 30 seconds. Longer notes are routed to Whisper
  **before** the call is spent, so a long shop-floor recording never hard-fails on the
  partner.
- Vachana's native Odia transcription is routed (`or` → `language_code=indic-auto`) but
  not measured here: there is no Odia clip on this machine yet. The English clip above is
  a real Vachana transcript, not a mock.

## Reviewed and not used

- **Featherless** — wired, keyed and tested, then removed. The key authenticates and lists
  50 models, but a one-token chat call answers `402 Insufficient credits`: no free tier, so
  the "fallback" could never answer on a fresh account. A dead fallback in the parse path is
  worse than no fallback — Gemini already retries three times per model. Removed from
  `providers.py`, `.env`, `verify_partners.py`, README and the UI labels.
- **Adaption** — a dataset/model-training platform. KiranaMind has no training loop to feed
  it, so wiring it would have been a logo, not a code path.

## Files

```
backend/providers.py        Gnani adapter + Whisper fallback + the chain
backend/verify_partners.py  offline proof of the chain, 15 checks, no keys
backend/app.py              chain call sites, parser, health payload
KiranaMind-frontend/app.js  provider chip + footer, from the response fields
README.md                   §4 Partner wiring
```
