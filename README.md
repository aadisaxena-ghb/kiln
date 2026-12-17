# Kiln B

Merge, split, convert, protect and OCR PDFs. Browser tools keep files on the device; engine tools (Python) upload, convert and delete.

- **Frontend:** static HTML/CSS/JS, installable and works offline once loaded (`sw.js`, `manifest.webmanifest`).
- **Engine:** `backend/` FastAPI + LibreOffice + Ghostscript + qpdf + Tesseract + pdf2docx.

## Run it on your computer (easiest)
1. Install Python 3.10+ (on Windows tick "Add Python to PATH").
2. Double-click `backend/run-local.bat` (Windows) or run `sh backend/run-local.sh`.
3. Open **http://127.0.0.1:8001**. The engine serves the site too, so there is nothing to configure.

**These work straight away:** PDF to Word, PDF to Excel, PDF to PowerPoint, Redact, Compare, Summarizer.
**These need a free program installed** (otherwise Kiln says which one is missing): LibreOffice (Word/PowerPoint/Excel to PDF), Ghostscript (Compress, PDF/A), qpdf (Protect, Unlock, Repair), Tesseract plus `pip install ocrmypdf` (OCR). HTML to PDF needs `pip install weasyprint` (on Windows it also needs GTK; the Docker/Render build includes everything).
**Translate PDF** needs a translation service: set `TRANSLATE_URL` (and optionally `TRANSLATE_KEY`) to a LibreTranslate server. Without it the tool says so.

## Put it online (one service, one link, like iLovePDF)
1. Push this folder to GitHub.
2. On Render: New > Blueprint > pick the repo. `render.yaml` builds everything (site + engine) into one Docker service.
3. Open the URL Render gives you. Done: no `KILN_API` needed.
The image is large (LibreOffice + OCR). The free tier has little memory and sleeps when idle, so the first request can be slow and OCR/Office files may fail; a paid instance is more reliable. Optional env vars: `MAX_MB` (default 25), `MAX_JOBS` (default 2), `TRANSLATE_URL`, `TRANSLATE_KEY`.

To host the site separately (for example on Vercel), set `window.KILN_API` in `config.js` to the engine URL and set `ALLOWED_ORIGINS` on the engine.

Or with Docker: `docker build -f backend/Dockerfile -t kiln . && docker run -p 8001:8000 kiln`, then open http://localhost:8001.

## Tests
    cd backend && pip install -r requirements.txt -r requirements-dev.txt && pytest -q
    npm i --no-save jsdom pdf-lib jszip && node tests/browser-tools.test.js   # needs qpdf installed

Engine tools upload the file and delete it right after conversion. Passwords for Protect/Unlock are sent to the engine over HTTPS and not stored.
