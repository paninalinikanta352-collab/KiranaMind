"""Partner adapters: Gnani Vachana (ASR) and Featherless (LLM fallback).

Both are optional. Each is used only when its key is present, and every call
fails *through* to the next provider instead of taking the request down with it.
That matters on hackathon Wi-Fi: a partner API that is down must never be the
reason a shopkeeper loses a note.

Env:
    GNANI_API_KEY        enables Gnani Vachana speech-to-text
    GNANI_MODEL          default prisma-v3.0
    ASR_PROVIDERS        comma order, default "gnani,groq"
    FEATHERLESS_API_KEY  enables Featherless as a Gemini fallback
    FEATHERLESS_MODEL    default Qwen/Qwen2.5-7B-Instruct
"""

from __future__ import annotations

import os
import wave
from pathlib import Path

import requests
from fastapi import HTTPException

GNANI_URL = "https://api.vachana.ai/stt/v3"
GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
FEATHERLESS_URL = "https://api.featherless.ai/v1/chat/completions"

# Vachana's REST endpoint refuses anything longer than 30 s. Checking first
# saves a round trip (and a billed request) on a long shop-floor recording.
GNANI_MAX_SECONDS = 28.0

# Whisper's confidence gates for "this segment is noise, not speech".
SILENCE_NO_SPEECH_PROB = 0.6
SILENCE_AVG_LOGPROB = -1.0

# Vachana speaks these ten; anything else (including Odia) goes to indic-auto
# and lets Prisma identify the language itself.
GNANI_LANGUAGES = {
    "bn": "bn-IN", "en": "en-IN", "gu": "gu-IN", "hi": "hi-IN", "kn": "kn-IN",
    "ml": "ml-IN", "mr": "mr-IN", "pa": "pa-IN", "ta": "ta-IN", "te": "te-IN",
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


def featherless_available() -> bool:
    return bool(_key("FEATHERLESS_API_KEY"))


def provider_status() -> dict:
    """What is wired, for the startup log. Never leaves the process."""
    return {
        "asr": [name for name in asr_order() if asr_available(name)],
        "parser": ["gemini"] + (["featherless"] if featherless_available() else []),
    }


# ------------------------------------------------------------------ ASR

def gnani_language(language: str | None) -> str:
    """Map a UI language to a Vachana code, or indic-auto when it is not offered."""
    if not language:
        return "indic-auto"
    return GNANI_LANGUAGES.get(language.lower(), "indic-auto")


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


# ------------------------------------------------------------------ LLM

def featherless_parse(prompt: str) -> str:
    """OpenAI-compatible chat call, used when the Gemini ladder is exhausted."""
    key = _key("FEATHERLESS_API_KEY")
    if not key:
        raise HTTPException(503, "Featherless key is not configured.")

    try:
        response = requests.post(
            FEATHERLESS_URL,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": _setting("FEATHERLESS_MODEL", "Qwen/Qwen2.5-7B-Instruct"),
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
                "max_tokens": 700,
            },
            timeout=60,
        )
    except requests.Timeout:
        raise HTTPException(504, "Featherless timed out.")
    except requests.RequestException as exc:
        raise HTTPException(502, f"Featherless unreachable: {type(exc).__name__}")

    if response.status_code != 200:
        raise HTTPException(
            502, f"Featherless failed: {response.status_code} {response.text[:200]}"
        )

    try:
        return response.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, ValueError):
        raise HTTPException(
            502, f"Featherless returned no message: {response.text[:200]}"
        )
