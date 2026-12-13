# KiranaMind demo video

`KiranaMind-demo.mp4` — 1080×1920 (9:16), 1:50, H.264 + AAC, 18.8 MB.
`KiranaMind-demo.srt` — the same English captions as a sidecar file.

## What is in it

| # | scene | screen |
|---|---|---|
| 1 | Title | brand card |
| 2 | The shop at a glance | dashboard, then the New update screen |
| 3 | Nothing saves without you | review/edit rows |
| 4 | Every movement, one list | inventory ledger |
| 5 | Search it, fix it, back it up | activity, export/import |
| 6 | No signup. No OTP. | shop setup sheet |
| 7 | Odia · Hindi · English | dashboard in Odia |
| 8 | Light, dark, phone, desktop | light theme dashboard |
| 9 | Built for the counter | applications + stack card |

## How it was made

- **Stills** are real captures of the running app at a 390×844 viewport, rendered in an
  iframe at 2.5× so text stays sharp, then cropped to phone ratio.
- **Voiceover** is Gemini TTS (`gemini-2.5-flash-preview-tts`, voice `Kore`, `en-IN`),
  one clip per scene, 10 clips total.
- **Composition** is Pillow (backgrounds, headlines, phone frames, caption plates) plus
  ffmpeg (slow zoom, caption overlays timed to each line, fades, concat, AAC mux).
- **Captions** are burned in *and* shipped as SRT, so the video works muted and as a
  soft-subs file.

## Rebuild

```powershell
cd video
python build_video.py
```

Cached narration lives in `build/audio/` — delete a clip to re-synthesise only that scene.
`shots.json` maps scene names to the captured screenshots; drop new captures in there and
re-run to refresh a screen without touching anything else.

Note: the free Gemini TTS tier allows 10 requests per day per model. Ten scenes is exactly
that budget, so a full re-render after changing narration waits for the daily reset.
