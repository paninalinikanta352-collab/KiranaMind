"""KiranaMind backend.

Flow: audio file -> Whisper (Groq) -> transcript -> Gemini -> inventory JSON.

Run: python -m uvicorn app:app --reload
Docs: http://localhost:8000/docs
"""

import json
import os
import re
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


def transcribe_audio(path: Path) -> str:
    """Send audio to Groq Whisper and return the transcript."""
    r = requests.post(
        "https://api.groq.com/openai/v1/audio/transcriptions",
        headers={"Authorization": f"Bearer {GROQ_KEY}"},
        files={"file": (path.name, open(path, "rb"))},
        data={"model": GROQ_MODEL, "language": "hi"},
        timeout=60,
    )
    if r.status_code != 200:
        raise HTTPException(502, f"Groq failed: {r.status_code} {r.text[:200]}")
    return r.json().get("text", "")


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
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
        params={"key": GEMINI_KEY},
        json={"contents": [{"parts": [{"text": prompt}]}]},
        timeout=60,
    )
    if r.status_code != 200:
        raise HTTPException(502, f"Gemini failed: {r.status_code} {r.text[:200]}")
    reply = r.json()["candidates"][0]["content"]["parts"][0]["text"]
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


@app.get("/api/health")
def health():
    """Report whether both API keys are present."""
    return {
        "status": "live",
        "keys": {"groq": bool(GROQ_KEY), "gemini": bool(GEMINI_KEY)},
    }


@app.post("/api/transcribe")
async def transcribe(file: UploadFile = File(...)):
    """Audio file -> plain transcript."""
    saved = UPLOADS / (file.filename or "voice.wav")
    saved.write_bytes(await file.read())
    text = transcribe_audio(saved)
    return {"text": text}


@app.post("/api/parse")
async def parse(text: str = Form(..., description="Transcript text to parse")):
    """Transcript text -> inventory JSON."""
    return parse_inventory(text)


@app.post("/api/process")
async def process(file: UploadFile = File(...)):
    """Full chain: audio file -> transcript -> inventory JSON."""
    saved = UPLOADS / (file.filename or "voice.wav")
    saved.write_bytes(await file.read())

    text = transcribe_audio(saved)
    inventory = parse_inventory(text)

    return {"transcript": text, "parsed": inventory}
