"""KiranaMind product video builder.

Stills (captured from the live phone-width app) -> Gemini TTS narration ->
1080x1920 frames with burned English captions -> one MP4 plus an SRT.

Run:  python build_video.py
Out:  C:\\Users\\panin\\OneDrive\\Desktop\\hackodisha-prep\\KiranaMind\\video\\KiranaMind-demo.mp4
"""

import base64
import json
import os
import subprocess
import textwrap
import wave
from pathlib import Path

import requests
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(r"C:\Users\panin\OneDrive\Desktop\hackodisha-prep\KiranaMind")
WORK = ROOT / "video"
BUILD = WORK / "build"
CAPS = BUILD / "captions"
CARDS = BUILD / "cards"
AUDIO = BUILD / "audio"

for folder in (WORK, BUILD, CAPS, CARDS, AUDIO):
    folder.mkdir(parents=True, exist_ok=True)

load_dotenv(ROOT / "backend" / ".env")
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")
TTS_MODEL = "gemini-2.5-flash-preview-tts"
TTS_VOICE = "Kore"

W, H = 1080, 1920
FPS = 30
PHONE_W, PHONE_H = 615, 1331          # 390:844 ratio, sits under the headline
PHONE_TOP = 348
CAPTION_TOP = 1780
PRE_ROLL = 0.45
TAIL = 0.65

FONT_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_SEMI = r"C:\Windows\Fonts\segoeui.ttf"
FONT_REG = r"C:\Windows\Fonts\segoeui.ttf"
FONT_LIGHT = r"C:\Windows\Fonts\segoeuisl.ttf"

SHOTS = json.loads((WORK / "shots.json").read_text(encoding="utf-8"))

SCENES = [
    {
        "id": "01-title",
        "kind": "title",
        "eyebrow": "HACKODISHA 2026  ·  APPLIED AI",
        "headline": "KiranaMind",
        "subline": "Speak your stock.\nLet the ledger write itself.",
        "narration": (
            "This is KiranaMind. A shopkeeper speaks, and the stock ledger writes itself. "
            "No typing, no register, no scanning."
        ),
        "captions": [
            "This is KiranaMind.",
            "A shopkeeper speaks, and the stock ledger writes itself.",
            "No typing, no register, no scanning.",
        ],
    },
    {
        "id": "02-dashboard",
        "kind": "shot",
        "shot": "dashboard",
        # The record screen rides the back half of the same line: the voice says
        # every number came from a spoken note, and the phone shows where it is spoken.
        "shot2": "update",
        "split": 0.58,
        "eyebrow": "THE SHOP AT A GLANCE",
        "headline": "One screen for the whole day",
        "shot2_eyebrow": "STEP ONE  ·  SPEAK",
        "shot2_headline": "Tap, talk, done",
        "narration": (
            "Here is the shop at a glance. Today's updates, this week's movement, "
            "the item that moved the most, and the notes that still need a human eye. "
            "Every number below came from a spoken note."
        ),
        "captions": [
            "Here is the shop at a glance:",
            "today's updates, this week's movement,",
            "the busiest item, and the notes that need a human eye.",
            "Every number came from a spoken note.",
        ],
    },
    {
        "id": "03-record",
        "kind": "shot",
        "shot": "update",
        "eyebrow": "STEP ONE  ·  SPEAK",
        "headline": "Tap, talk, done",
        "narration": "",
        "captions": [],
    },
    {
        "id": "04-review",
        "kind": "shot",
        "shot": "review",
        "eyebrow": "STEP TWO  ·  CHECK",
        "headline": "Nothing saves without you",
        "narration": (
            "Nothing is saved automatically. The parsed stock appears as editable rows. "
            "Fix a name, a quantity, or a unit. Add a missing item, or move a row to another group. "
            "You confirm only when it is right."
        ),
        "captions": [
            "Nothing is saved automatically.",
            "The parsed stock appears as editable rows.",
            "Fix a name, a quantity, or a unit. Add a missing item.",
            "You confirm only when it is right.",
        ],
    },
    {
        "id": "05-inventory",
        "kind": "shot",
        "shot": "inventory",
        "eyebrow": "THE LEDGER",
        "headline": "Every movement, one list",
        "narration": (
            "Inventory lists every movement as a ledger. Green is stock in, red is sold, "
            "amber asks for a second look. No starting stock is invented, so no number lies."
        ),
        "captions": [
            "Inventory lists every movement as a ledger.",
            "Green is stock in. Red is sold. Amber needs a look.",
            "No starting stock is invented, so no number lies.",
        ],
    },
    {
        "id": "06-history",
        "kind": "shot",
        "shot": "history",
        "eyebrow": "THE RECORD",
        "headline": "Search it, fix it, back it up",
        "narration": (
            "Activity keeps the full record. Search by transcript, filter by workflow, "
            "open a saved note, fix it in place, or delete it. Export the ledger to JSON "
            "and import it on another phone."
        ),
        "captions": [
            "Activity keeps the full record.",
            "Search by transcript, filter by workflow.",
            "Open a note, fix it in place, or delete it.",
            "Export the ledger to JSON and import it on another phone.",
        ],
    },
    {
        "id": "07-shop",
        "kind": "shot",
        "shot": "shop",
        "eyebrow": "YOUR SHOP",
        "headline": "No signup. No OTP.",
        "narration": (
            "First run asks one question: your shop name. It stays in this browser. "
            "No signup, no OTP, no account on a server."
        ),
        "captions": [
            "First run asks one question: your shop name.",
            "It stays in this browser.",
            "No signup, no OTP, no server account.",
        ],
    },
    {
        "id": "08-odia",
        "kind": "shot",
        "shot": "odia",
        "eyebrow": "LOCAL FIRST",
        "headline": "ଓଡ଼ିଆ · हिंदी · English",
        "narration": (
            "The interface speaks Odia and Hindi, and keeps your work while you switch. "
            "Voice input follows the language you pick."
        ),
        "captions": [
            "The interface speaks Odia and Hindi, and keeps your work.",
            "Voice input follows the language you pick.",
        ],
    },
    {
        "id": "09-light",
        "kind": "shot",
        "shot": "light",
        "eyebrow": "EVERY COUNTER",
        "headline": "Light, dark, phone, desktop",
        "narration": (
            "Light or dark, phone or desktop, the same layout and the same data. "
            "It installs from a URL, not an app store."
        ),
        "captions": [
            "Light or dark, phone or desktop.",
            "Same layout, same data, no app store.",
        ],
    },
    {
        "id": "10-closing",
        "kind": "closing",
        "eyebrow": "WHERE IT FITS",
        "headline": "Built for the counter",
        "points": [
            "Kirana and general stores",
            "Pharmacies and hardware shops",
            "Distributors taking stock in the field",
            "Any counter still running on a notebook",
        ],
        "narration": (
            "KiranaMind fits any counter still running on a notebook: kirana stores, pharmacies, "
            "hardware shops, and distributors taking stock in the field. FastAPI and Groq Whisper "
            "behind, Gemini parsing in the middle, a reviewable ledger in front. "
            "Speak once. The books stay clean."
        ),
        "captions": [
            "KiranaMind fits any counter still running on a notebook:",
            "kirana stores, pharmacies, hardware shops, distributors.",
            "FastAPI and Whisper behind, Gemini in the middle,",
            "a reviewable ledger in front.",
            "Speak once. The books stay clean.",
        ],
    },
]


# ---------------------------------------------------------------- narration

def tts(text: str, out: Path, attempts: int = 4) -> float:
    """Gemini TTS -> 24 kHz mono WAV. Returns the duration in seconds."""
    words = max(len(text.split()), 1)
    expected = words / 2.6          # ~2.6 spoken words per second
    floor = max(1.2, expected * 0.62)

    if out.exists() and out.stat().st_size > 2000:
        with wave.open(str(out), "rb") as handle:
            seconds = handle.getnframes() / handle.getframerate()
        if seconds >= floor:
            return seconds
        print(f"    cached {out.name} too short ({seconds:.2f}s for {words} words) — regenerating")
        out.unlink()

    payload = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": TTS_VOICE}},
                "languageCode": "en-IN",
            },
        },
    }
    last = ""
    for attempt in range(attempts):
        try:
            response = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{TTS_MODEL}:generateContent",
                params={"key": GEMINI_KEY},
                json=payload,
                timeout=120,
            )
        except requests.RequestException as exc:
            last = f"network {type(exc).__name__}"
        else:
            if response.status_code == 200:
                parts = response.json()["candidates"][0]["content"]["parts"]
                # A long line can come back split across several inlineData parts.
                chunks = [
                    base64.b64decode(part["inlineData"]["data"])
                    for part in parts
                    if "inlineData" in part
                ]
                pcm = b"".join(chunks)
                with wave.open(str(out), "wb") as handle:
                    handle.setnchannels(1)
                    handle.setsampwidth(2)
                    handle.setframerate(24000)
                    handle.writeframes(pcm)
                seconds = len(pcm) / 2 / 24000
                if seconds < floor:
                    last = f"truncated audio {seconds:.2f}s for {words} words"
                    print(f"    tts short: {last}")
                else:
                    print(f"    tts ok  {seconds:.2f}s  {out.name}")
                    return seconds
            last = f"{response.status_code} {response.text[:90]}"
        wait = 2 + attempt * 3
        print(f"    tts retry in {wait}s ({last})")
        import time
        time.sleep(wait)
    raise RuntimeError(f"TTS failed for {out.name}: {last}")


# ---------------------------------------------------------------- artwork

def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def background() -> Image.Image:
    """Dark green vertical gradient with a soft glow behind the phone."""
    base = Image.new("RGB", (W, H), "#06110b")
    draw = ImageDraw.Draw(base)
    for y in range(H):
        blend = y / H
        draw.line(
            [(0, y), (W, y)],
            fill=(
                int(6 + 8 * blend),
                int(17 + 22 * blend),
                int(11 + 14 * blend),
            ),
        )
    glow = Image.new("RGB", (W, H), "#000000")
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse([W * 0.08, 300, W * 0.92, 1560], fill="#123c26")
    glow = glow.filter(ImageFilter.GaussianBlur(190))
    base = Image.blend(base, glow, 0.55)
    return base


def wrap(draw: ImageDraw.ImageDraw, text: str, font_obj, max_width: int) -> list[str]:
    words, lines, line = text.split(), [], ""
    for word in words:
        probe = f"{line} {word}".strip()
        if draw.textlength(probe, font=font_obj) <= max_width:
            line = probe
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def brand(draw: ImageDraw.ImageDraw) -> None:
    draw.ellipse([86, 92, 118, 124], fill="#4fbf7f")
    draw.ellipse([104, 108, 126, 130], fill="#8fe0ab")
    draw.text((146, 88), "KIRANAMIND", font=font(FONT_SEMI, 30), fill="#cfe8d6")


def headline(draw: ImageDraw.ImageDraw, text: str, top: int, size: int = 68, max_lines: int = 3) -> int:
    face = font(FONT_BOLD, size)
    lines = wrap(draw, text, face, W - 140)[:max_lines]
    y = top
    for line in lines:
        width = draw.textlength(line, font=face)
        draw.text(((W - width) / 2, y), line, font=face, fill="#f2f8f2")
        y += int(size * 1.16)
    return y


def phone_frame(card: Image.Image, shot_path: str) -> None:
    source = Image.open(shot_path).convert("RGB")
    phone = source.resize((PHONE_W, PHONE_H), Image.LANCZOS)

    radius = 46
    mask = Image.new("L", (PHONE_W, PHONE_H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, PHONE_W - 1, PHONE_H - 1], radius, fill=255)

    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    offset_x = (W - PHONE_W) // 2
    sdraw.rounded_rectangle(
        [offset_x - 12, PHONE_TOP - 12, offset_x + PHONE_W + 12, PHONE_TOP + PHONE_H + 12],
        radius + 12,
        fill=(0, 0, 0, 150),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(34))
    card.paste(shadow, (0, 0), shadow)

    frame = Image.new("RGBA", (PHONE_W, PHONE_H), (0, 0, 0, 0))
    frame.paste(phone, (0, 0))
    card.paste(frame, (offset_x, PHONE_TOP), mask)

    border = ImageDraw.Draw(card)
    border.rounded_rectangle(
        [offset_x - 3, PHONE_TOP - 3, offset_x + PHONE_W + 2, PHONE_TOP + PHONE_H + 2],
        radius + 3,
        outline="#2c5a3c",
        width=3,
    )


def card_shot(scene: dict) -> Path:
    card = background()
    draw = ImageDraw.Draw(card)
    brand(draw)
    draw.text((86, 176), scene["eyebrow"], font=font(FONT_SEMI, 26), fill="#7fd7a1")
    headline(draw, scene["headline"], 224, size=62)
    phone_frame(card, SHOTS[scene["shot"]])
    out = CARDS / f"{scene['id']}.png"
    card.save(out)
    return out


def card_title(scene: dict, closing: bool = False) -> Path:
    card = background()
    draw = ImageDraw.Draw(card)
    brand(draw)

    if not closing:
        face = font(FONT_BOLD, 128)
        width = draw.textlength(scene["headline"], font=face)
        draw.text(((W - width) / 2, 620), scene["headline"], font=face, fill="#f4faf4")
        draw.line([(W / 2 - 70, 800), (W / 2 + 70, 800)], fill="#4fbf7f", width=5)
        face2 = font(FONT_LIGHT, 54)
        y = 880
        for line in scene["subline"].split("\n"):
            width = draw.textlength(line, font=face2)
            draw.text(((W - width) / 2, y), line, font=face2, fill="#cfe3d6")
            y += 78
        draw.text(
            (86, H - 320), scene["eyebrow"], font=font(FONT_SEMI, 26), fill="#6f9079"
        )
    else:
        draw.text((86, 380), scene["eyebrow"], font=font(FONT_SEMI, 26), fill="#7fd7a1")
        headline(draw, scene["headline"], 430, size=76)
        y = 640
        for point in scene["points"]:
            draw.ellipse([96, y + 14, 114, y + 32], fill="#4fbf7f")
            draw.text((136, y), point, font=font(FONT_REG, 40), fill="#dcecdd")
            y += 82
        draw.line([(86, y + 30), (W - 86, y + 30)], fill="#1e3a29", width=2)
        draw.text((86, y + 64), "FastAPI  ·  Groq Whisper  ·  Gemini  ·  IndexedDB", font=font(FONT_SEMI, 30), fill="#8fb79c")
        draw.text((86, y + 116), "Speak once. The books stay clean.", font=font(FONT_LIGHT, 42), fill="#e8f4ea")
        draw.text((86, y + 220), "Built by Olivia  ·  discord.gg/ojailbreaks", font=font(FONT_REG, 26), fill="#6f9079")

    out = CARDS / f"{scene['id']}.png"
    card.save(out)
    return out


def caption_png(text: str, index: int) -> Path:
    """Transparent 1080x1920 overlay with one caption line block."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    face = font(FONT_SEMI, 36)

    lines = textwrap.wrap(text, width=46) or [text]
    lines = lines[:2]
    line_height = 46
    block_h = len(lines) * line_height
    pad_x, pad_y = 30, 22
    widest = max(draw.textlength(line, font=face) for line in lines)
    box_w = min(W - 72, widest + pad_x * 2)
    box_h = block_h + pad_y * 2
    x0 = (W - box_w) / 2
    y0 = CAPTION_TOP - pad_y

    draw.rounded_rectangle([x0, y0, x0 + box_w, y0 + box_h], 24, fill=(4, 12, 8, 210), outline=(60, 120, 82, 215), width=2)
    y = y0 + pad_y - 6
    for line in lines:
        width = draw.textlength(line, font=face)
        draw.text(((W - width) / 2, y), line, font=face, fill="#f6fbf6")
        y += line_height

    out = CAPS / f"cap_{index:03d}.png"
    layer.save(out)
    return out


# ---------------------------------------------------------------- render

def spread(captions: list[str], start: float, span: float) -> list[tuple[float, float, str]]:
    """Lay cues across the spoken span, weighted by text length."""
    if not captions or span <= 0:
        return []
    weights = [max(len(c), 12) for c in captions]
    total_weight = sum(weights)
    out = []
    cursor = start
    for text, weight in zip(captions, weights):
        duration = span * weight / total_weight
        out.append((cursor, cursor + duration, text))
        cursor += duration
    return out


def run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed:\n{' '.join(cmd)}\n{result.stderr[-1600:]}")


def srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build() -> None:
    ffmpeg = json.loads(
        subprocess.run(
            ["python", "-c", "import imageio_ffmpeg, json; print(json.dumps(imageio_ffmpeg.get_ffmpeg_exe()))"],
            capture_output=True,
            text=True,
        ).stdout
    )

    def render_piece(name: str, card: Path, voice: Path, audio_start: float, audio_len: float,
                     total: float, cue_block: list[tuple[float, float, str]]) -> Path:
        """One card held for `total` seconds with its slice of narration."""
        frames = int(round(total * FPS))
        filters = [
            f"[0:v]scale={W * 2}:{H * 2},"
            f"zoompan=z='min(1+0.055*on/{frames},1.055)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},format=yuv420p[bg]"
        ]
        current = "bg"
        caption_args = []
        for idx, (text, cstart, cend) in enumerate(
            [(cue[2], cue[0], cue[1]) for cue in cue_block], start=1
        ):
            overlay = caption_png(text, CUE_COUNTER[0])
            CUE_COUNTER[0] += 1
            caption_args += ["-i", str(overlay)]
            filters.append(f"[{idx}:v]format=rgba,scale={W}:{H}[cap{idx}]")
            filters.append(
                f"[{current}][cap{idx}]overlay=0:0:enable='between(t,{cstart:.3f},{cend:.3f})'[v{idx}]"
            )
            current = f"v{idx}"
        filters.append(f"[{current}]fade=t=in:st=0:d=0.24,fade=t=out:st={total - 0.26:.3f}:d=0.26[vout]")

        cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(card)]
        cmd += caption_args
        if audio_len > 0.01:
            cmd += ["-ss", f"{audio_start:.3f}", "-t", f"{audio_len:.3f}", "-i", str(voice)]
        else:
            cmd += ["-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=r=24000:cl=mono"]

        audio_index = len(caption_args) // 2 + 1
        if audio_len > 0.01:
            delay = int(PRE_ROLL * 1000) if audio_start < 0.01 else 0
            audio_filter = f"adelay={delay}|{delay},apad" if delay else "apad"
        else:
            audio_filter = "anull"

        cmd += [
            "-filter_complex", ";".join(filters),
            "-map", "[vout]",
            "-af", audio_filter,
            "-map", f"{audio_index}:a",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
            "-t", f"{total:.3f}",
            str(BUILD / f"{name}.mp4"),
        ]
        run(cmd)
        return BUILD / f"{name}.mp4"

    timeline = []
    srt_entries = []
    clock = 0.0
    CUE_COUNTER = [0]

    for scene in SCENES:
        if not scene.get("narration"):
            continue
        print(f"[scene] {scene['id']}")
        voice = AUDIO / f"{scene['id']}.wav"
        speech = tts(scene["narration"], voice)

        if scene["kind"] == "shot" and scene.get("shot2") and speech > 4:
            # Two visuals under one spoken line: split the audio, split the cues.
            split_at = round(speech * scene.get("split", 0.55), 3)
            weights = [max(len(c), 12) for c in scene["captions"]]
            total_weight = sum(weights)
            cumulative, first_cues = 0, 0
            for weight in weights:
                cumulative += weight
                if cumulative / total_weight <= scene.get("split", 0.55):
                    first_cues += 1
            # Both halves need a line: a silent card between captions reads as a bug.
            first_cues = max(1, min(first_cues, len(scene["captions"]) - 1))
            head_cues = scene["captions"][:first_cues]
            tail_cues = scene["captions"][first_cues:]

            head_total = round(PRE_ROLL + split_at + 0.10, 3)
            head_block = spread(head_cues, PRE_ROLL, split_at)
            piece = render_piece(f"{scene['id']}a", card_shot(scene), voice, 0.0, split_at, head_total, head_block)
            timeline.append(piece)
            for start, end, text in head_block:
                srt_entries.append((start + clock, end + clock, text))
            clock += head_total

            tail_len = round(speech - split_at, 3)
            tail_total = round(tail_len + TAIL, 3)
            scene_tail = dict(scene)
            scene_tail["shot"] = scene["shot2"]
            scene_tail["eyebrow"] = scene.get("shot2_eyebrow", scene["eyebrow"])
            scene_tail["headline"] = scene.get("shot2_headline", scene["headline"])
            tail_block = spread(tail_cues, 0.0, tail_len)
            piece = render_piece(f"{scene['id']}b", card_shot(scene_tail), voice, split_at, tail_len, tail_total, tail_block)
            timeline.append(piece)
            for start, end, text in tail_block:
                srt_entries.append((start + clock, end + clock, text))
            clock += tail_total
            print(f"    split {split_at:.2f}s + {tail_len:.2f}s")
            continue

        total = round(PRE_ROLL + speech + TAIL, 3)
        card = card_title(scene, closing=scene["kind"] == "closing") if scene["kind"] != "shot" else card_shot(scene)
        cue_block = spread(scene["captions"], PRE_ROLL, speech)
        piece = render_piece(scene["id"], card, voice, 0.0, speech, total, cue_block)
        timeline.append(piece)
        for start, end, text in cue_block:
            srt_entries.append((start + clock, end + clock, text))
        clock += total
        print(f"    scene {total:.2f}s  (running {clock:.2f}s)")

    listing = BUILD / "concat.txt"
    listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in timeline), encoding="utf-8")
    final = WORK / "KiranaMind-demo.mp4"
    run([
        ffmpeg, "-y", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(listing),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart",
        str(final),
    ])

    srt = WORK / "KiranaMind-demo.srt"
    blocks = []
    for number, (start, end, text) in enumerate(srt_entries, start=1):
        blocks.append(f"{number}\n{srt_time(start)} --> {srt_time(end)}\n{text}\n")
    srt.write_text("\n".join(blocks), encoding="utf-8")

    print(f"\nvideo: {final}  ({final.stat().st_size / 1024 / 1024:.1f} MB, {clock:.1f}s)")
    print(f"subs : {srt}")
    print(f"scenes: {len(SCENES)}  captions: {len(srt_entries)}")


if __name__ == "__main__":
    build()
