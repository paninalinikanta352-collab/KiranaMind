"""Partner adapters for the Gnani API Platform, with fallbacks behind them.

Three Gnani models, one key, one base URL:

    Prisma v3.0   speech-to-text   POST /stt/v3
    Evon v3.5     structured parse OpenAI-compatible POST /v1/chat/completions
    Timbre v3.0   text-to-speech   POST /api/v1/tts/inference

Each one fails *through* to its fallback instead of taking the request down with
it — a partner API that is down must never be the reason a shopkeeper loses a
note. Speech-to-text falls through to Groq Whisper, the parser falls through to
Gemini. Speech output has no fallback: the button only appears when a Gnani key
is present.

Env:
    GNANI_API_KEY        enables Prisma, Evon and Timbre
    GNANI_MODEL          Prisma model, default prisma-v3.0
    ASR_PROVIDERS        comma order, default "gnani,groq"
    GROQ_API_KEY         Whisper key (the fallback and the no-Gnani default)
    PARSER_PROVIDERS     comma order, default "gnani,gemini"
    GEMINI_API_KEY       the parser fallback
    GNANI_LLM_MODEL      default evon-v3.5
    GNANI_TTS_MODEL      default timbre-v3.0
    GNANI_TTS_VOICE      default Shivani (speaks all ten Timbre languages)
"""

from __future__ import annotations

import os
import wave
from pathlib import Path

import requests
from fastapi import HTTPException

GNANI_BASE = "https://api.vachana.ai"
GNANI_URL = f"{GNANI_BASE}/stt/v3"
GNANI_LLM_URL = f"{GNANI_BASE}/v1/chat/completions"
GNANI_TTS_URL = f"{GNANI_BASE}/api/v1/tts/inference"
GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"

# Vachana's REST endpoint refuses anything longer than 30 s. Checking first
# saves a round trip (and a billed request) on a long shop-floor recording.
GNANI_MAX_SECONDS = 28.0

# Timbre takes 2,048 characters. A read-back is one sentence; anything past this
# is a client bug, not a shop note.
GNANI_TTS_MAX_CHARS = 1200

# Whisper's confidence gates for "this segment is noise, not speech".
SILENCE_NO_SPEECH_PROB = 0.6
SILENCE_AVG_LOGPROB = -1.0

# Vachana speaks these ten; anything else (including Odia) goes to indic-auto
# and lets Prisma identify the language itself.
GNANI_LANGUAGES = {
    "bn": "bn-IN", "en": "en-IN", "gu": "gu-IN", "hi": "hi-IN", "kn": "kn-IN",
    "ml": "ml-IN", "mr": "mr-IN", "pa": "pa-IN", "ta": "ta-IN", "te": "te-IN",
}

# Timbre's ten, plus the code-mixed voice. There is no Odia voice on Timbre, so
# an Odia UI reads back in Hindi — the words are the shopkeeper's own, in Latin
# script, and `hi-en` pronounces those correctly.
GNANI_TTS_LANGUAGES = {
    "en": "en-IN", "hi": "hi-en", "or": "hi-en",
    "en-IN": "en-IN", "hi-IN": "hi-IN", "hi-en": "hi-en",
}


def _key(name: str) -> str:
    """Read a key at call time — app.py loads .env after importing this module."""
    return os.getenv(name, "").strip()


def _setting(name: str, default: str) -> str:
    return os.getenv(name, default).strip() or default


# ------------------------------------------------------------------ status

def asr_order() -> list[str]:
    raw = _setting("ASR_PROVIDERS", "gnani,groq")
    order = [part.strip().lower() for part in raw.split(",") if part.strip()]
    return order or ["groq"]


def asr_available(name: str) -> bool:
    if name == "gnani":
        return bool(_key("GNANI_API_KEY"))
    if name == "groq":
        return bool(_key("GROQ_API_KEY"))
    return False


def asr_configured() -> bool:
    return any(asr_available(name) for name in asr_order())


def parser_order() -> list[str]:
    raw = _setting("PARSER_PROVIDERS", "gnani,gemini")
    order = [part.strip().lower() for part in raw.split(",") if part.strip()]
    return order or ["gemini"]


def parser_available(name: str) -> bool:
    if name == "gnani":
        return bool(_key("GNANI_API_KEY"))
    if name == "gemini":
        return bool(_key("GEMINI_API_KEY"))
    return False


def parser_configured() -> bool:
    return any(parser_available(name) for name in parser_order())


def tts_available() -> bool:
    return bool(_key("GNANI_API_KEY"))


def provider_status() -> dict:
    """What is wired, for the startup log. Never leaves the process."""
    return {
        "asr": [name for name in asr_order() if asr_available(name)],
        "parser": [name for name in parser_order() if parser_available(name)],
        "tts": ["gnani"] if tts_available() else [],
    }


# ------------------------------------------------------------------ ASR

def gnani_language(language: str | None) -> str:
    """Map a UI language to a Vachana code, or indic-auto when it is not offered."""
    if not language:
        return "indic-auto"
    return GNANI_LANGUAGES.get(language.lower(), "indic-auto")


def tts_language(language: str | None) -> str:
    """Map a UI language to a Timbre code. Code-mixed Hinglish is the default:
    every transcript Prisma returns is codemix, so Latin item names are the norm."""
    if not language:
        return "hi-en"
    return GNANI_TTS_LANGUAGES.get(language.strip(), "hi-en")


def _wav_seconds(path: Path) -> float | None:
    """Duration of a WAV upload, or None when the container cannot tell us."""
    if path.suffix.lower() != ".wav":
        return None
    try:
        with wave.open(str(path), "rb") as handle:
            rate = handle.getframerate() or 1
            return handle.getnframes() / rate
    except (wave.Error, EOFError, OSError):
        return None


def _gnani_error(response: requests.Response, body: dict) -> HTTPException:
    """Turn Vachana's two error envelopes into one status + readable detail.

    Auth and rate limits come back as {"detail": {"error_code", "message"}};
    request failures come back as {"success": false, "error": {"type", "message"}}.
    """
    gateway = body.get("detail") if isinstance(body.get("detail"), dict) else {}
    error = body.get("error") if isinstance(body.get("error"), dict) else {}
    code = str(gateway.get("error_code") or error.get("type") or "").strip()
    message = str(gateway.get("message") or error.get("message") or "").strip()

    if response.status_code == 429 or code == "RATE_LIMITED":
        return HTTPException(429, "Gnani is rate limiting. Try again in a moment.")
    if response.status_code in (401, 403) or code in {
        "MISSING_API_KEY", "INVALID_API_KEY", "FORBIDDEN", "SCOPE_NOT_ALLOWED",
    }:
        # A dead key is our problem, not the caller's: report it as upstream.
        return HTTPException(502, f"Gnani rejected the API key ({code or response.status_code}).")
    if response.status_code == 400:
        return HTTPException(502, f"Gnani cannot take this clip: {code or 'bad request'}.")
    return HTTPException(
        502, f"Gnani failed: {response.status_code} {message or code or 'no detail'}"
    )


def _gnani_transcribe(path: Path, language: str | None) -> str:
    """Vachana REST. `codemix` keeps English words in Latin script — exactly what
    the parser wants from a Hinglish note."""
    key = _key("GNANI_API_KEY")
    if not key:
        raise HTTPException(503, "Gnani key is not configured.")

    model = _setting("GNANI_MODEL", "prisma-v3.0")
    seconds = _wav_seconds(path)
    if seconds is not None and seconds > GNANI_MAX_SECONDS:
        raise HTTPException(
            502,
            f"Gnani takes clips up to 30 s (this one is {seconds:.1f} s).",
        )

    data = {"model": model, "language_code": gnani_language(language)}
    if model.startswith("prisma-v3"):
        data["format"] = "codemix"
    else:
        data["format"] = "transcribe"

    with path.open("rb") as audio:
        try:
            response = requests.post(
                GNANI_URL,
                headers={"X-API-Key-ID": key},
                files={"audio_file": (path.name, audio, "application/octet-stream")},
                data=data,
                timeout=60,
            )
        except requests.Timeout:
            raise HTTPException(504, "Gnani transcription timed out.")
        except requests.RequestException as exc:
            raise HTTPException(502, f"Gnani unreachable: {type(exc).__name__}")

    try:
        body = response.json() if response.content else {}
    except ValueError:
        body = {}

    if response.status_code != 200:
        raise _gnani_error(response, body)
    if not body.get("success", False):
        raise _gnani_error(response, body)
    return str(body.get("transcript", "")).strip()


def _groq_transcribe(path: Path, language: str | None) -> str:
    """Whisper via Groq, with the silence gate that drops hallucinated lines."""
    key = _key("GROQ_API_KEY")
    if not key:
        raise HTTPException(503, "Groq key is not configured.")

    data = {
        "model": _setting("GROQ_TRANSCRIBE_MODEL", "whisper-large-v3"),
        "response_format": "verbose_json",
    }
    if language:
        data["language"] = language
    with path.open("rb") as audio:
        try:
            response = requests.post(
                GROQ_URL,
                headers={"Authorization": f"Bearer {key}"},
                files={"file": (path.name, audio)},
                data=data,
                timeout=90,
            )
        except requests.Timeout:
            raise HTTPException(504, "Groq transcription timed out. Retry with a shorter clip.")
        except requests.RequestException as exc:
            raise HTTPException(502, f"Groq unreachable: {type(exc).__name__}")

    if response.status_code != 200:
        raise HTTPException(502, f"Groq failed: {response.status_code} {response.text[:200]}")

    payload = response.json()
    segments = payload.get("segments")
    if isinstance(segments, list) and segments:
        # Whisper invents lines ("you", "Thank you.") over room noise. Its own
        # confidence scores mark those segments; drop them before the parser
        # sees a sentence that was never spoken.
        kept = [
            str(segment.get("text", "")).strip()
            for segment in segments
            if float(segment.get("no_speech_prob", 0) or 0) <= SILENCE_NO_SPEECH_PROB
            and float(segment.get("avg_logprob", 0) or 0) >= SILENCE_AVG_LOGPROB
        ]
        return " ".join(part for part in kept if part).strip()

    return str(payload.get("text", "")).strip()


_ADAPTERS = {"gnani": _gnani_transcribe, "groq": _groq_transcribe}


def transcribe_audio(path: Path, language: str | None = None) -> tuple[str, str]:
    """Try each configured ASR provider in order. Returns (text, provider).

    An empty transcript is not a failure here — a silent clip produces one from
    every provider, and the route turns that into a 422. A provider that errors
    is skipped so the next one still gets the same bytes.
    """
    failures: list[str] = []
    tried: list[str] = []

    for name in asr_order():
        adapter = _ADAPTERS.get(name)
        if adapter is None:
            failures.append(f"{name}: unknown provider")
            continue
        if not asr_available(name):
            failures.append(f"{name}: no key")
            continue
        tried.append(name)
        try:
            text = adapter(path, language)
        except HTTPException as exc:
            failures.append(f"{name}: {exc.detail}")
            continue
        if text:
            return text, name
        failures.append(f"{name}: no speech")

    if not tried:
        raise HTTPException(
            503,
            "No speech-to-text provider configured. "
            f"Set GNANI_API_KEY or GROQ_API_KEY ({', '.join(failures)}).",
        )
    if all(part.endswith(": no speech") for part in failures):
        return "", tried[-1]
    raise HTTPException(
        502, "Speech-to-text failed on every provider. " + " | ".join(failures)
    )


# ------------------------------------------------------------------ LLM (parse)

def evon_complete(system: str, user: str) -> str:
    """One Evon chat completion, JSON mode, thinking off.

    OpenAI-compatible on purpose: the same request body works with the
    `openai` SDK pointed at this base URL, and the key rides in `X-API-Key-ID`
    exactly as Prisma's does.
    """
    key = _key("GNANI_API_KEY")
    if not key:
        raise HTTPException(503, "Gnani key is not configured.")

    payload = {
        "model": _setting("GNANI_LLM_MODEL", "evon-v3.5"),
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        # Extraction, not conversation: zero temperature, no thinking budget.
        # Thinking would be billed output tokens for a job that has one answer.
        "temperature": 0,
        "max_tokens": max(64, int(_setting("GNANI_LLM_MAX_TOKENS", "1200"))),
        "reasoning_effort": "none",
        "response_format": {"type": "json_object"},
    }

    try:
        response = requests.post(
            GNANI_LLM_URL,
            headers={"X-API-Key-ID": key},
            json=payload,
            timeout=60,
        )
    except requests.Timeout:
        raise HTTPException(504, "Gnani Evon timed out.")
    except requests.RequestException as exc:
        raise HTTPException(502, f"Gnani Evon unreachable: {type(exc).__name__}")

    try:
        body = response.json() if response.content else {}
    except ValueError:
        body = {}

    if response.status_code != 200:
        raise _gnani_error(response, body)

    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise HTTPException(502, "Gnani Evon returned no message content.")
    if not content:
        raise HTTPException(502, "Gnani Evon returned an empty message.")
    return str(content).strip()


# ------------------------------------------------------------------ TTS

def timbre_speak(text: str, language: str | None = None) -> tuple[bytes, str]:
    """Text -> WAV bytes through Timbre v3.0. Returns (audio, content type).

    The REST inference endpoint answers binary audio on success and a JSON
    error envelope on failure, so the failure path parses first and the
    success path never touches JSON.
    """
    key = _key("GNANI_API_KEY")
    if not key:
        raise HTTPException(503, "Gnani key is not configured, so speech output is off.")

    text = " ".join(text.split())
    if not text:
        raise HTTPException(422, "There is nothing to read back yet.")
    if len(text) > GNANI_TTS_MAX_CHARS:
        text = text[:GNANI_TTS_MAX_CHARS].rsplit(" ", 1)[0]

    payload = {
        "text": text,
        "voice": _setting("GNANI_TTS_VOICE", "Shivani"),
        "model": _setting("GNANI_TTS_MODEL", "timbre-v3.0"),
        "language": tts_language(language),
        # 22.05 kHz mono is the smallest WAV a phone browser plays everywhere.
        "audio_config": {"sample_rate": 22050, "container": "wav"},
    }

    try:
        response = requests.post(
            GNANI_TTS_URL,
            headers={"X-API-Key-ID": key},
            json=payload,
            timeout=60,
        )
    except requests.Timeout:
        raise HTTPException(504, "Gnani Timbre timed out.")
    except requests.RequestException as exc:
        raise HTTPException(502, f"Gnani Timbre unreachable: {type(exc).__name__}")

    if response.status_code != 200:
        try:
            body = response.json() if response.content else {}
        except ValueError:
            body = {}
        raise _gnani_error(response, body)

    if not response.content:
        raise HTTPException(502, "Gnani Timbre returned no audio.")

    media_type = (response.headers or {}).get("content-type") or "audio/wav"
    return response.content, media_type.split(";")[0].strip() or "audio/wav"

