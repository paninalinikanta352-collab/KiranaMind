"""Generate KiranaMind brand assets with Pillow.

Flat, geometric, matches the app's green/cream palette. No model needed, fully
reproducible: change a colour here and re-run.

Out:
    brand/app-icon.png            1024 square, transparent outside the tile
    brand/app-icon-512.png
    brand/app-icon-192.png
    brand/favicon.ico             16/32/48/64/128/256
    brand/cover.png               1200x630  (OG / GitHub social)
    brand/cover-1920x1080.png     video thumbnail / slide cover

Run: python brand/make_brand_assets.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parent

FONT_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_LIGHT = r"C:\Windows\Fonts\segoeuisl.ttf"
FONT_REG = r"C:\Windows\Fonts\segoeui.ttf"
FONT_SEMI = r"C:\Windows\Fonts\segoeuib.ttf"

GREEN_DARK = (9, 26, 16)
GREEN_DEEP = (13, 40, 25)
GREEN_MID = (38, 120, 75)
GREEN_BRIGHT = (79, 191, 127)
GREEN_PALE = (143, 224, 171)
CREAM = (245, 239, 225)
CREAM_LINE = (176, 192, 170)
INK = (242, 248, 242)


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def gradient(size: tuple[int, int], top: tuple, bottom: tuple) -> Image.Image:
    w, h = size
    base = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(1, h - 1)
        base.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return base.resize((w, h), Image.BILINEAR)


def radial(size: tuple[int, int], center: tuple[float, float], radius: float,
           colour: tuple[int, int, int], alpha: int, blur: float) -> Image.Image:
    w, h = size
    layer = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(layer)
    cx, cy = center[0] * w, center[1] * h
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=alpha)
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    glow = Image.new("RGB", (w, h), colour)
    return glow, layer


def paste_rotated(canvas: Image.Image, layer: Image.Image, center: tuple[float, float],
                  angle: float) -> None:
    rotated = layer.rotate(angle, resample=Image.BICUBIC, expand=True)
    x = int(center[0] - rotated.width / 2)
    y = int(center[1] - rotated.height / 2)
    canvas.alpha_composite(rotated, (x, y))


def rounded(size: tuple[int, int], radius: int, fill, outline=None, width: int = 0) -> Image.Image:
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(
        [0, 0, size[0] - 1, size[1] - 1], radius, fill=fill, outline=outline, width=width
    )
    return layer


def receipt(size: tuple[int, int], lines: int = 4) -> Image.Image:
    """Cream paper with a torn/zigzag bottom edge and faint ruled lines."""
    w, h = size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    tooth = int(w * 0.055)
    body_h = h - tooth
    draw.rounded_rectangle([0, 0, w - 1, body_h], int(w * 0.045), fill=CREAM)
    for index in range(int(w / tooth) + 1):
        x = index * tooth
        draw.polygon([(x, body_h), (x + tooth / 2, h), (x + tooth, body_h)], fill=CREAM)

    inset = int(w * 0.14)
    top = int(h * 0.17)
    step = int(h * 0.13)
    for index in range(lines):
        width = w - inset * 2 - (int(w * 0.18) if index % 2 else 0)
        draw.rounded_rectangle(
            [inset, top + index * step, inset + width, top + index * step + int(h * 0.032)],
            int(h * 0.016),
            fill=(*CREAM_LINE, 230),
        )
    return layer


def make_icon(path: Path, size: int = 1024) -> None:
    scale = 4
    s = size * scale
    tile_radius = int(s * 0.224)

    canvas = gradient((s, s), GREEN_DEEP, GREEN_MID).convert("RGBA")
    glow_rgb, glow_mask = radial((s, s), (0.5, 0.42), s * 0.55, (74, 170, 112), 150, s * 0.09)
    canvas = Image.composite(glow_rgb, canvas.convert("RGB"), glow_mask).convert("RGBA")

    # Pale squares behind the paper — the app's brand-mark motif.
    for cx, cy, angle, alpha, side in (
        (0.315, 0.305, -16, 120, 0.100),
        (0.255, 0.375, -16, 70, 0.082),
    ):
        sq = rounded((int(s * side), int(s * side)), int(s * side * 0.26), (*GREEN_PALE, alpha))
        paste_rotated(canvas, sq, (cx * s, cy * s), angle)

    paper = receipt((int(s * 0.38), int(s * 0.50)), lines=4)
    paste_rotated(canvas, paper, (0.475 * s, 0.525 * s), -5)

    # Speech bubble, cream dots.
    bw, bh = int(s * 0.245), int(s * 0.175)
    bubble = Image.new("RGBA", (bw, bh + int(bh * 0.22)), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(bubble)
    bdraw.rounded_rectangle([0, 0, bw - 1, bh], int(s * 0.086), fill=(*GREEN_BRIGHT, 255))
    tail = int(bw * 0.16)
    bdraw.polygon(
        [(int(bw * 0.22), bh - 2), (int(bw * 0.22) + tail, bh - 2), (int(bw * 0.18), bh + int(bh * 0.20))],
        fill=(*GREEN_BRIGHT, 255),
    )
    dot_r = int(s * 0.0145)
    mid = bh // 2
    for offset in (-1, 0, 1):
        cx = bw // 2 + offset * int(s * 0.036)
        bdraw.ellipse([cx - dot_r, mid - dot_r, cx + dot_r, mid + dot_r], fill=CREAM)
    paste_rotated(canvas, bubble, (0.665 * s, 0.300 * s), 8)

    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, s - 1, s - 1], tile_radius, fill=255)
    canvas.putalpha(mask)

    canvas.resize((size, size), Image.LANCZOS).save(path)
    print(f"  icon {path.name} {size}x{size}")


def make_cover(path: Path, width: int, height: int) -> None:
    scale = 2
    w, h = width * scale, height * scale
    margin = int(w * 0.072)

    canvas = gradient((w, h), (6, 18, 11), (14, 45, 29)).convert("RGBA")
    glow_rgb, glow_mask = radial((w, h), (0.74, 0.46), w * 0.42, (48, 132, 82), 165, w * 0.05)
    canvas = Image.composite(glow_rgb, canvas.convert("RGB"), glow_mask).convert("RGBA")

    # Sound arcs, left of the device.
    arcs = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    adraw = ImageDraw.Draw(arcs)
    for radius in (0.10, 0.145, 0.19):
        r = w * radius
        cx, cy = w * 0.665, h * 0.53
        adraw.arc([cx - r, cy - r, cx + r, cy + r], -52, 52,
                  fill=(*GREEN_BRIGHT, 70), width=max(2, int(w * 0.0035)))
    canvas.alpha_composite(arcs)

    # Device with a tiny ledger UI.
    pw, ph = int(w * 0.175), int(h * 0.66)
    px, py = int(w * 0.705), int(h * 0.17)
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        [px - 10, py - 10, px + pw + 10, py + ph + 10], int(w * 0.03), fill=(0, 0, 0, 140)
    )
    canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(w * 0.012)))
    canvas.alpha_composite(rounded((pw, ph), int(w * 0.028), (9, 26, 16, 255),
                                  outline=(44, 90, 60, 255), width=max(2, int(w * 0.0018))), (px, py))

    inner = ImageDraw.Draw(canvas)
    pad = int(pw * 0.12)
    inner.rounded_rectangle(
        [px + pad, py + pad, px + pw - pad, py + pad + int(ph * 0.03)],
        int(ph * 0.014), fill=(38, 120, 75, 255),
    )
    for index in range(3):
        top = py + int(ph * 0.12) + index * int(ph * 0.115)
        inner.rounded_rectangle(
            [px + pad, top, px + pw - pad, top + int(ph * 0.085)],
            int(ph * 0.016), fill=(20, 48, 32, 255), outline=(40, 84, 56, 255), width=1,
        )
        dot = int(ph * 0.012)
        inner.ellipse(
            [px + pad + int(pw * 0.08) - dot, top + int(ph * 0.031) - dot,
             px + pad + int(pw * 0.08) + dot, top + int(ph * 0.031) + dot],
            fill=(*GREEN_BRIGHT, 255),
        )
        inner.rounded_rectangle(
            [px + pad + int(pw * 0.20), top + int(ph * 0.030),
             px + pw - pad - int(pw * 0.10), top + int(ph * 0.052)],
            int(ph * 0.008), fill=(120, 150, 130, 200),
        )
    inner.rounded_rectangle(
        [px + pad, py + ph - int(ph * 0.14), px + pw - pad, py + ph - pad],
        int(ph * 0.020), fill=(*GREEN_MID, 255),
    )

    # Paper card peeking from behind the device.
    paper = receipt((int(w * 0.145), int(h * 0.30)), lines=3)
    paste_rotated(canvas, paper, (0.632 * w, 0.52 * h), -9)

    # Wordmark.
    draw = ImageDraw.Draw(canvas)
    mark = int(w * 0.017)
    for index, (dx, dy) in enumerate(((0, 0), (mark * 1.35, mark * 1.35))):
        draw.rounded_rectangle(
            [margin + dx, int(h * 0.115) + dy, margin + dx + mark, int(h * 0.115) + dy + mark],
            int(mark * 0.3), fill=(*GREEN_BRIGHT, 235 if index == 0 else 150),
        )
    draw.text((margin + mark * 2.4, int(h * 0.104)), "KIRANAMIND",
              font=font(FONT_SEMI, int(w * 0.0165)), fill=(207, 232, 214))

    # Copy block.
    draw.text((margin, int(h * 0.30)), "HACKODISHA 2026  ·  APPLIED AI",
              font=font(FONT_SEMI, int(w * 0.0145)), fill=(127, 215, 161))
    draw.text((margin, int(h * 0.355)), "KiranaMind",
              font=font(FONT_BOLD, int(w * 0.070)), fill=INK)
    draw.line([(margin, int(h * 0.575)), (margin + int(w * 0.085), int(h * 0.575))],
              fill=(*GREEN_BRIGHT, 255), width=max(3, int(w * 0.0035)))
    draw.text((margin, int(h * 0.615)), "Speak your stock.",
              font=font(FONT_LIGHT, int(w * 0.026)), fill=(214, 234, 219))
    draw.text((margin, int(h * 0.665)), "Let the ledger write itself.",
              font=font(FONT_LIGHT, int(w * 0.026)), fill=(214, 234, 219))
    draw.text((margin, int(h * 0.855)),
              "FastAPI  ·  Gemini  ·  Gnani Vachana  ·  Groq Whisper  ·  IndexedDB",
              font=font(FONT_REG, int(w * 0.0125)), fill=(137, 168, 146))

    canvas.convert("RGB").resize((width, height), Image.LANCZOS).save(path, quality=95)
    print(f"  cover {path.name} {width}x{height}")


def main() -> None:
    print("brand assets")
    make_icon(OUT / "app-icon.png", 1024)
    make_icon(OUT / "app-icon-512.png", 512)
    make_icon(OUT / "app-icon-192.png", 192)

    ico_sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    with Image.open(OUT / "app-icon.png") as icon:
        icon.save(OUT / "favicon.ico", sizes=ico_sizes)
    print("  favicon.ico 16-256")

    make_cover(OUT / "cover.png", 1200, 630)
    make_cover(OUT / "cover-1920x1080.png", 1920, 1080)


if __name__ == "__main__":
    main()
