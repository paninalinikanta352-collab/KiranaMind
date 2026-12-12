"""KiranaMind backend.

Flow: audio file -> Whisper (Groq) -> transcript -> Gemini -> inventory JSON.

Run: python -m uvicorn app:app --reload
Docs: http://localhost:8000/docs
"""

import json
import os
import random
import re
import time
import uuid
from pathlib import Path

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")

GROQ_KEY = os.getenv("GROQ_API_KEY", "")
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_TRANSCRIBE_MODEL", "whisper-large-v3")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")

# Gemini answers 503/429 when a model is hot. Fall through this ladder instead.
GEMINI_FALLBACKS = [
    m.strip()
    for m in os.getenv(
        "GEMINI_FALLBACK_MODELS",
        "gemini-3.6-flash,gemini-3.5-flash,gemini-flash-latest",
    ).split(",")
    if m.strip()
]
GEMINI_ATTEMPTS = max(1, int(os.getenv("GEMINI_ATTEMPTS", "3")))
GEMINI_TIMEOUT = int(os.getenv("GEMINI_TIMEOUT", "30"))
RETRY_STATUSES = {429, 500, 502, 503, 504}

# Deterministic JSON out; the parser below is tolerant of fences either way.
GEMINI_GENERATION_CONFIG = {
    "temperature": 0,
    "responseMimeType": "application/json",
}

if not GROQ_KEY or not GEMINI_KEY:
    print("WARNING: API keys missing in .env - transcribe/parse will fail")

app = FastAPI(title="KiranaMind", description="Speak your stock, not your register.")

# Local development: the frontend runs from a different origin.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOADS = ROOT / "uploads"
UPLOADS.mkdir(exist_ok=True)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
UPLOAD_CHUNK_BYTES = 1024 * 1024
ALLOWED_EXTENSIONS = {".wav", ".mp3", ".webm", ".m4a", ".ogg", ".mpeg"}


def save_upload(file: UploadFile) -> Path:
    """Stream an upload to disk under a generated name, capped at 10 MB.

    The client filename is only used for its extension: a multipart name of
    "..\\..\\evil.wav" would otherwise escape uploads/, and two notes with the
    same name would overwrite each other.
    """
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"Unsupported audio format: {ext or 'none'}")

    saved = UPLOADS / f"{uuid.uuid4().hex}{ext}"
    size = 0
    try:
        with saved.open("wb") as out:
            while chunk := file.file.read(UPLOAD_CHUNK_BYTES):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "Audio file is too large (max 10 MB)")
                out.write(chunk)
    except HTTPException:
        saved.unlink(missing_ok=True)
        raise
    except OSError as exc:
        saved.unlink(missing_ok=True)
        raise HTTPException(500, f"Could not store the upload: {type(exc).__name__}")

    if size == 0:
        saved.unlink(missing_ok=True)
        raise HTTPException(400, "That audio file is empty")
    return saved


def transcribe_audio(path: Path) -> str:
    """Send audio to Groq Whisper and return the transcript."""
    with open(path, "rb") as audio:
        try:
            r = requests.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {GROQ_KEY}"},
                files={"file": (path.name, audio)},
                data={"model": GROQ_MODEL, "language": "hi"},
                timeout=90,
            )
        except requests.Timeout:
            raise HTTPException(504, "Groq transcription timed out. Retry with a shorter clip.")
        except requests.RequestException as exc:
            raise HTTPException(502, f"Groq unreachable: {type(exc).__name__}")

    if r.status_code != 200:
        raise HTTPException(502, f"Groq failed: {r.status_code} {r.text[:200]}")
    return r.json().get("text", "").strip()


class GeminiError(Exception):
    """Upstream failure with the model name and HTTP status kept separate."""

    def __init__(self, model: str, status: int, detail: str) -> None:
        self.model = model
        self.status = status
        self.detail = detail
        super().__init__(f"{model}: {status} {detail}")


def gemini_once(model: str, prompt: str) -> str:
    """One Gemini round trip. Network faults surface as retryable 504s."""
    try:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            params={"key": GEMINI_KEY},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": GEMINI_GENERATION_CONFIG,
            },
            timeout=GEMINI_TIMEOUT,
        )
    except requests.Timeout:
        raise GeminiError(model, 504, f"read timeout after {GEMINI_TIMEOUT}s")
    except requests.RequestException as exc:
        raise GeminiError(model, 502, f"{type(exc).__name__}: {exc}")

    if r.status_code != 200:
        raise GeminiError(model, r.status_code, r.text[:200])

    try:
        parts = r.json()["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, ValueError):
        raise GeminiError(model, 502, f"no candidates in reply: {r.text[:200]}")
    return "".join(part.get("text", "") for part in parts)


def gemini_generate(prompt: str) -> str:
    """Try the configured model, then the fallbacks, retrying while the model is hot.

    A hot model answers 503 UNAVAILABLE or times out; both are temporary, so retry
    with backoff before moving down the ladder. A retired model name answers 404;
    that is permanent, so walk to the next one immediately.
    """
    models: list[str] = []
    for name in [GEMINI_MODEL, *GEMINI_FALLBACKS]:
        if name and name not in models:
            models.append(name)

    failures: list[str] = []
    for model in models:
        for attempt in range(GEMINI_ATTEMPTS):
            try:
                return gemini_once(model, prompt)
            except GeminiError as exc:
                failures.append(str(exc))
                if exc.status not in RETRY_STATUSES:
                    break
                if attempt + 1 < GEMINI_ATTEMPTS:
                    time.sleep(1.5 * (2**attempt) + random.uniform(0, 0.4))

    raise HTTPException(
        503,
        f"Gemini is busy right now (tried {', '.join(models)}). "
        f"Wait a few seconds and retry. Last error: {failures[-1] if failures else 'none'}",
    )


def parse_inventory(text: str) -> dict:
    """Extract stock_in / sold / unknown from a transcript using Gemini."""
    prompt = f"""Tum ek Hindi/Hinglish inventory parser ho.
Input voice se nikla text hai. isme items bath ho sakte hain:
- stock AANE (in): chawal aaya, 5kg chawal aaya
- stock JAANA (sold): biscuit bik gaye, 2 packet biscuit khatam
- garbage/irrelevant baat

Sirf NEECHE WALI strict JSON output do, AUR kuch nahi --
```json
{{
  "stock_in": [{{"item": "...", "qty": 1, "unit": "kg|packet|piece"}}],
  "sold": [{{"item": "...", "qty": 1}}],
  "unknown": ["jo samajh nahi aaya, wo words"]
}}
```
Rules: qty number; item singular lowercase; koi extra text nahi.

Voice text: \"{text}\" """
    reply = gemini_generate(prompt)
    return safe_json(reply)


def safe_json(reply: str) -> dict:
    """Pull the first JSON object out of the model reply (fences included)."""
    m = re.search(r"\{.*\}", reply, re.S)
    if not m:
        raise HTTPException(502, f"No JSON found in reply: {reply[:200]}")
    try:
        return json.loads(m.group())
    except json.JSONDecodeError as e:
        raise HTTPException(502, f"Invalid JSON: {e}")


@app.get("/api/")
@app.get("/api/health")
def health():
    """Report whether both API keys are present."""
    return {
        "status": "live",
        "keys": {"groq": bool(GROQ_KEY), "gemini": bool(GEMINI_KEY)},
    }


@app.post("/api/transcribe")
def transcribe(file: UploadFile = File(...)):
    """Audio file -> plain transcript."""
    saved = save_upload(file)
    try:
        text = transcribe_audio(saved)
    finally:
        saved.unlink(missing_ok=True)
    return {"text": text, "transcript": text}


@app.post("/api/parse")
async def parse(text: str = Form(..., description="Transcript text to parse")):
    """Transcript text -> inventory JSON."""
    return parse_inventory(text)


@app.post("/api/process")
def process(file: UploadFile = File(...)):
    """Full chain: audio file -> transcript -> inventory JSON."""
    saved = save_upload(file)
    try:
        text = transcribe_audio(saved)
        inventory = parse_inventory(text)
    finally:
        saved.unlink(missing_ok=True)

    return {"transcript": text, "parsed": inventory}
