# KiranaMind frontend

A no-build HTML, CSS, and vanilla JavaScript interface for turning a shop voice note into inventory changes.

Processed results open in an editable review screen — fix the transcript, item names, quantities, units, or type (stock added / sold / needs review), add or delete items, then tap **Confirm & save update**. Nothing is stored until you confirm; Discard throws the result away. Confirmed results are stored in the browser's IndexedDB and can later be edited or deleted from Activity, and items flagged "Needs review" have a Fix shortcut on the dashboard. The dashboard shows saved run counts, stock-in/sold/review entry counts, a review queue, recent activity, and an inventory movement ledger. The ledger is not a live stock-on-hand balance because the API contract has no starting inventory or inventory-read endpoint. Saved activity can be searched, filtered, exported as a JSON backup, and imported on another browser. Source audio is not retained.

## Run the frontend

1. Open PowerShell in this folder.
2. Start the local page server:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\serve.ps1
   ```

3. Open <http://localhost:5500> in a browser.

The local server uses PowerShell and the .NET runtime already included with Windows. Keep its PowerShell window open while using the page; press Ctrl+C to stop it.

## Connect the backend

This frontend is built against [`paninalinikanta352-collab/KiranaMind`](https://github.com/paninalinikanta352-collab/KiranaMind)'s FastAPI routes at `http://localhost:8000` by default:

- `POST /api/process` accepts an audio `file` and returns the transcript plus parsed inventory.
- `POST /api/transcribe` accepts an audio `file` and the current backend returns `{"text":"..."}`. The frontend also accepts `{"transcript":"..."}` for compatibility with the README contract.
- `POST /api/parse` accepts a form field named `text` and returns parsed inventory.
- `GET /api/health` supplies a liveness flag plus a `ready` boolean that drives the header indicator. It no longer names which upstream key is missing.

Start the FastAPI backend separately, for example:

```powershell
uvicorn app:app --reload --port 8000
```

If your backend runs elsewhere, change the `api-base-url` meta tag in `index.html`. Configure FastAPI CORS to allow `http://localhost:5500` so the browser can call the API.

The frontend supports WAV, MP3, and WEBM files up to 10 MB, microphone recording, audio preview, transcription-only, text parsing, and one-step voice-to-inventory processing. It handles `unknown` values returned as strings. Microphone recording requires browser microphone permission; localhost is a secure origin for this feature. The workspace follows a desktop sidebar layout and collapses into a mobile navigation layout on smaller screens.

The backend currently does not expose inventory or saved-history read/write routes. Processed results are saved in this browser's IndexedDB and can be exported/imported as a JSON backup. This is per-browser storage, not a shared server database. The backend's `uploads/` folder holds source audio separately.

## UI dependencies

The app behavior uses vanilla JavaScript and needs no build step. daisyUI card, button, and badge styles load from a CDN. Typography uses readable system fonts, including the operating system's Hindi-capable fallback. The local stylesheet provides layout, responsive rules, and core appearance.

Do not put Groq, Gemini, or other secret API keys in frontend files. Keep those keys in the backend environment.
