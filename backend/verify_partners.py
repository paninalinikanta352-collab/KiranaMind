"""Prove the partner chain without keys, network or quota.

Fakes `requests.post`, walks every branch of the provider chain, prints PASS/FAIL
per case and exits non-zero if anything fails. Import-safe: it never starts the
server and never touches the real `.env`.

Run:
    cd backend
    python verify_partners.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# Fake keys before importing: providers reads the environment per call.
os.environ["GNANI_API_KEY"] = "verify-gnani"
os.environ["GROQ_API_KEY"] = "verify-groq"
os.environ["FEATHERLESS_API_KEY"] = "verify-featherless"
os.environ.setdefault("ASR_PROVIDERS", "gnani,groq")

import providers  # noqa: E402
from fastapi import HTTPException  # noqa: E402

CALLS: list[tuple[str, dict]] = []
PASSED = 0


class Fake:
    def __init__(self, status: int, body: dict) -> None:
        self.status_code = status
        self._body = body
        self.content = json.dumps(body).encode()
        self.text = json.dumps(body)

    def json(self):
        return self._body


def fake_post(handler):
    def post(url, **kwargs):
        CALLS.append((url, kwargs))
        return handler(url, kwargs)

    return post


def make_wav(name: str, seconds: float) -> Path:
    path = Path(tempfile.gettempdir()) / name
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(b"\x00\x00" * int(16000 * seconds))
    return path


GNANI_OK = {"success": True, "transcript": "10 kilo chawal aaya", "model": "prisma-v3.0"}
GROQ_OK = {
    "text": "10 kilo chawal aaya",
    "segments": [{"text": "10 kilo chawal aaya", "no_speech_prob": 0.02, "avg_logprob": -0.2}],
}
WAV = make_wav("km_verify_short.wav", 6.0)
LONG = make_wav("km_verify_long.wav", 34.0)


def check(name: str, handler, expect_text: str, expect_provider: str, expect_calls: int) -> None:
    global PASSED
    CALLS.clear()
    providers.requests.post = fake_post(handler)
    text, provider = providers.transcribe_audio(WAV, "hi")
    ok = text == expect_text and provider == expect_provider and len(CALLS) == expect_calls
    print(f"  {'PASS' if ok else 'FAIL'}  {name:<26} -> {provider:<6} calls={len(CALLS)}")
    if not ok:
        raise SystemExit(
            f"      got text={text!r} provider={provider!r} calls={len(CALLS)}"
        )
    PASSED += 1


def gnani(url: str) -> bool:
    return "vachana" in url


def assert_unit(name: str, condition: bool, detail: str = "") -> None:
    global PASSED
    print(f"  {'PASS' if condition else 'FAIL'}  {name:<26} {detail}")
    if not condition:
        raise SystemExit(f"      {detail}")
    PASSED += 1


print("provider chain (network faked, keys fake)\n")

# 1. Gnani answers first, with the request shape Vachana documents.
def both_ok(url, _kwargs):
    return Fake(200, GNANI_OK) if gnani(url) else Fake(200, GROQ_OK)


check("gnani ok", both_ok, "10 kilo chawal aaya", "gnani", 1)
form = CALLS[0][1]["data"]
assert_unit("gnani key header", CALLS[0][1]["headers"]["X-API-Key-ID"] == "verify-gnani")
assert_unit("gnani model", form["model"] == "prisma-v3.0", form["model"])
assert_unit("hindi -> hi-IN", form["language_code"] == "hi-IN", form["language_code"])
assert_unit("v3 format=codemix", form["format"] == "codemix", form["format"])

# 2. Gnani rate limited.
def gnani_429(url, _kwargs):
    if gnani(url):
        return Fake(429, {"detail": {"error_code": "RATE_LIMITED", "message": "one at a time"}})
    return Fake(200, GROQ_OK)


check("gnani 429 -> groq", gnani_429, "10 kilo chawal aaya", "groq", 2)

# 3. Dead Gnani key.
def gnani_403(url, _kwargs):
    if gnani(url):
        return Fake(403, {"detail": {"error_code": "INVALID_API_KEY", "message": "nope"}})
    return Fake(200, GROQ_OK)


check("gnani 403 -> groq", gnani_403, "10 kilo chawal aaya", "groq", 2)

# 4. Gnani rejects the clip.
def gnani_400(url, _kwargs):
    if gnani(url):
        return Fake(400, {"success": False, "error": {"type": "MAX_AUDIO_DURATION_EXCEEDED"}})
    return Fake(200, GROQ_OK)


check("gnani 400 -> groq", gnani_400, "10 kilo chawal aaya", "groq", 2)

# 5. Gnani down.
def gnani_503(url, _kwargs):
    if gnani(url):
        return Fake(503, {"success": False, "error": {"type": "SERVICE_UNAVAILABLE"}})
    return Fake(200, GROQ_OK)


check("gnani 503 -> groq", gnani_503, "10 kilo chawal aaya", "groq", 2)

# 6. Silence from both: empty transcript, not an exception (the route makes it 422).
def both_silent(url, _kwargs):
    if gnani(url):
        return Fake(200, {"success": True, "transcript": ""})
    return Fake(200, {"text": "", "segments": []})


check("silence -> empty", both_silent, "", "groq", 2)

# 7. Odia is not a Vachana code -> indic-auto.
CALLS.clear()
providers.requests.post = fake_post(both_ok)
providers.transcribe_audio(WAV, "or")
assert_unit("odia -> indic-auto", CALLS[0][1]["data"]["language_code"] == "indic-auto")

# 8. A 34-second clip never reaches Gnani (Vachana caps at 30 s).
CALLS.clear()
providers.requests.post = fake_post(both_ok)
_, provider = providers.transcribe_audio(LONG, None)
assert_unit("34 s clip skips gnani", provider == "groq" and len(CALLS) == 1, provider)

# 9. Every provider down -> 502 naming both.
def all_down(_url, _kwargs):
    return Fake(500, {"success": False, "error": {"type": "INTERNAL_SERVER_ERROR"}})


providers.requests.post = fake_post(all_down)
try:
    providers.transcribe_audio(WAV, "hi")
except HTTPException as exc:
    assert_unit(
        "all down -> 502",
        exc.status_code == 502 and "gnani" in exc.detail and "groq" in exc.detail,
        exc.detail[:70],
    )
else:
    raise SystemExit("      all providers down should raise 502")

# 10. No ASR keys at all -> 503.
os.environ["GNANI_API_KEY"] = ""
os.environ["GROQ_API_KEY"] = ""
try:
    providers.transcribe_audio(WAV, None)
except HTTPException as exc:
    assert_unit("no keys -> 503", exc.status_code == 503, exc.detail[:70])
else:
    raise SystemExit("      no keys should raise 503")
os.environ["GNANI_API_KEY"] = "verify-gnani"
os.environ["GROQ_API_KEY"] = "verify-groq"

# 11. Parser fallback: Gemini spent -> Featherless answers.
import app as appmod  # noqa: E402

ORIGINAL_FEATHERLESS_AVAILABLE = providers.featherless_available
PARSE = {"stock_in": [{"item": "chawal", "qty": 10, "unit": "kg"}], "sold": [], "unknown": []}


def gemini_dead(_prompt):
    raise HTTPException(503, "Gemini is busy right now (tried everything).")


appmod.gemini_generate = gemini_dead
providers.featherless_parse = lambda _prompt: "```json\n" + json.dumps(PARSE) + "\n```"
data, parser = appmod.parse_inventory("10 kilo chawal aaya")
assert_unit(
    "gemini spent -> featherless",
    parser == "featherless" and data["stock_in"][0]["item"] == "chawal",
    parser,
)

# 12. No Featherless key -> the Gemini error surfaces untouched.
providers.featherless_available = lambda: False
try:
    appmod.parse_inventory("10 kilo chawal aaya")
except HTTPException as exc:
    assert_unit("gemini spent, no fallback", exc.status_code == 503, f"{exc.status_code}")
else:
    raise SystemExit("      should re-raise the Gemini error")
providers.featherless_available = ORIGINAL_FEATHERLESS_AVAILABLE

# 13. Health names the wired adapters.
health = appmod.health()
assert_unit(
    "health names providers",
    health["providers"]["asr"] == ["gnani", "groq"]
    and health["providers"]["parser"] == ["gemini", "featherless"],
    json.dumps(health["providers"]),
)

print(f"\n{PASSED} checks passed — Gnani, Groq, Gemini and Featherless all wired.")
