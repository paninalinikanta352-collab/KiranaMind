"""Check every API key against the live endpoint it belongs to.

Reads backend/.env, prints one line per key with what the provider actually said,
and exits non-zero when a key that is *set* does not work. Unset optional keys are
reported as "not set", not as a failure.

Run:
    cd backend
    python check_keys.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import wave
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

GNANI_URL = "https://api.vachana.ai/stt/v3"
GEMINI_MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models"


def key(name: str) -> str:
    return os.getenv(name, "").strip()


def mask(value: str) -> str:
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}…{value[-4:]}"


def silence_wav(seconds: float = 0.8) -> Path:
    path = Path(tempfile.gettempdir()) / "km_keycheck.wav"
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(b"\x00\x00" * int(16000 * seconds))
    return path


def probe_gnani() -> tuple[str, str, bool]:
    """Returns (state, detail, required)."""
    value = key("GNANI_API_KEY")
    if not value:
        return "not set", "sign up: https://app.gnani.ai/voice/", False
    try:
        response = requests.post(
            GNANI_URL,
            headers={"X-API-Key-ID": value},
            files={"audio_file": ("probe.wav", silence_wav().read_bytes(), "audio/wav")},
            data={
                "model": os.getenv("GNANI_MODEL", "prisma-v3.0"),
                "language_code": "indic-auto",
                "format": "codemix",
            },
            timeout=60,
        )
    except requests.RequestException as exc:
        return "unreachable", type(exc).__name__, True

    body: dict = {}
    try:
        body = response.json() if response.content else {}
    except ValueError:
        pass
    gateway = body.get("detail") if isinstance(body.get("detail"), dict) else {}
    error = body.get("error") if isinstance(body.get("error"), dict) else {}
    code = str(gateway.get("error_code") or error.get("type") or "")

    if response.status_code == 200 and body.get("success"):
        heard = str(body.get("transcript", "")).strip()
        detected = body.get("detected_language_code", "?")
        return "ok", f"model={body.get('model', '?')} detected={detected} heard={heard!r}", True
    if code in {"MISSING_API_KEY", "INVALID_API_KEY"} or response.status_code == 401:
        return "rejected", f"{code or 401} — key is wrong or revoked", True
    if code == "SCOPE_NOT_ALLOWED" or response.status_code == 403:
        return "no scope", "key is valid but lacks the STT scope — enable it in the console", True
    if response.status_code == 429:
        return "rate limited", "key works, quota/rate is the limit right now", True
    if response.status_code == 402:
        return "no credits", "key works, the account needs credits", True
    return "error", f"{response.status_code} {code or response.text[:120]}", True


def probe_gemini() -> tuple[str, str, bool]:
    value = key("GEMINI_API_KEY")
    if not value:
        return "missing", "required for parsing — https://aistudio.google.com/apikey", True
    try:
        response = requests.get(GEMINI_MODELS_URL, params={"key": value}, timeout=30)
    except requests.RequestException as exc:
        return "unreachable", type(exc).__name__, True
    if response.status_code == 400:
        return "rejected", "400 — key is wrong or revoked", True
    if response.status_code != 200:
        return "error", f"{response.status_code} {response.text[:120]}", True
    try:
        total = len(response.json().get("models", []))
    except ValueError:
        total = 0
    return "ok", f"{total} models visible", True


def main() -> int:
    print("API key check — live calls\n")
    rows = [
        ("Gnani Vachana", "GNANI_API_KEY", probe_gnani),
        ("Gemini", "GEMINI_API_KEY", probe_gemini),
    ]
    failures = 0
    for name, env_name, probe in rows:
        state, detail, required = probe()
        value = key(env_name)
        shown = mask(value) if value else "—"
        flag = "PASS" if state in {"ok", "not set"} else "FAIL"
        if flag == "FAIL":
            failures += 1
        print(f"  {flag}  {name:<14} {shown:<12} {state:<12} {detail}")

    print()
    if failures:
        print(f"{failures} key(s) set but not working — fix above.")
        return 1

    configured = [n for n, e in (("gnani", "GNANI_API_KEY"),) if key(e)]
    if configured:
        print(f"configured: {', '.join(configured)} — restart uvicorn and check /api/health")
    else:
        print("no partner keys yet: the app runs Whisper + Gemini only.")
        print("backend/.env already has the slot: GNANI_API_KEY=")
    return 0


if __name__ == "__main__":
    sys.exit(main())
