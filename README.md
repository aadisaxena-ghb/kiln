# Kiln — Privacy-First Hybrid PDF & Document Suite

**30 document tools in one installable PWA — 13 run 100% client-side in your browser with zero uploads, and 17 run on a stateless FastAPI + Docker engine for heavy conversions, OCR, redaction, and Office rendering.**

Built with a **zero-build-step vanilla frontend** (HTML, CSS, ES6+ JavaScript, Service Worker) and a **containerized Python backend** (FastAPI, PyMuPDF, LibreOffice, Ghostscript, Tesseract OCR, pikepdf, WeasyPrint).

---

## Why This Project Stands Out

- **Hybrid Privacy-First Architecture:** Lightweight PDF and image operations run directly on the user's device via `pdf-lib`, `pdf.js`, and `JSZip` — files never leave the browser and work offline once loaded. Heavy workloads offload seamlessly to a FastAPI engine.
- **Defense-in-Depth Security:**
  - **SSRF Guardrails on URL-to-PDF (`html2pdf`):** Validates `http`/`https` schemes, resolves DNS, and blocks non-global/private/loopback/link-local IPs across the initial request, HTTP redirects, and WeasyPrint subresource fetches.
  - **True Content Redaction (`redact`):** Permanently removes matched text and underlying image pixels using PyMuPDF redaction annotations with PDF garbage collection (`garbage=4, clean=True`), plus built-in regex detection for emails, phone numbers, Aadhaar, and PAN numbers.
  - **Ephemeral, Bounded Execution:** Streaming upload size limits (`MAX_MB`, default `25 MB`), per-request isolated `tempfile` directories cleaned up immediately via Starlette `BackgroundTask`, non-blocking concurrency throttling (`BoundedSemaphore`), subprocess timeouts, and 256-bit AES encryption (pikepdf).
- **Zero-Framework Frontend Craft:** Accessible `<dialog>` modals, interactive `pdf.js` page thumbnails (visual selection, drag-and-drop/arrow reordering, page duplication, and live rotation previews across Split, Remove, Organize, and Rotate), keyboard-accessible Before/After compression preview slider, one-click output chaining (`Compress`, `Protect`, `Page numbers`), light/dark theme toggle with circular View Transitions wipe, custom kiln-firing loading animation, `IntersectionObserver` scroll reveals, `prefers-reduced-motion` support, global drag-and-drop smart tool matching, keyboard shortcuts (`/`, `M`, `Esc`), URL hash deep-linking (`#merge`, `#ocr`, etc.), and offline PWA caching (`sw.js`).
- **Flexible Deployment:** Runs as a single unified service (FastAPI serves the static UI and dynamically injects `/config.js`) or split across static hosting (e.g. Vercel with security headers in `vercel.json`) + an API container (Docker / Render Blueprint via `render.yaml`).

---

## Architecture Overview

```text
+-------------------------------------------------------------------+
|  Frontend (index.html, style.css, app.js, sw.js)                  |
|  - Installable PWA (network-first app shell, cache-first CDNs)    |
|  - 13 Browser Tools (pdf-lib, pdf.js, JSZip, Canvas) -> 0 uploads |
|  - 17 Engine Tools  -> POST /convert/{tool} via window.KILN_API   |
+---------------------------------+---------------------------------+
                                  | HTTPS (multipart/form-data)
                                  v
+-------------------------------------------------------------------+
|  Python Engine (backend/main.py, backend/extra.py)                |
|  - FastAPI + Uvicorn + BoundedSemaphore concurrency guard         |
|  - Isolated temp workspace per job -> deleted after FileResponse  |
|  - LibreOffice | Ghostscript | Tesseract | pikepdf | PyMuPDF         |
|  - pdf2docx    | python-pptx | openpyxl | WeasyPrint              |
+-------------------------------------------------------------------+
```

---

## Tool Catalog (30 Tools)

| Category | Browser-Only (Zero Upload, Works Offline) | Python Engine (Upload, Convert, Auto-Delete) |
| :--- | :--- | :--- |
| **Organize** | Merge PDF, Split PDF (extract or ZIP), Remove pages, Organize PDF, Rotate PDF, Crop PDF | — |
| **Convert to PDF** | JPG / PNG / WebP to PDF | Word to PDF (`.doc/.docx/.odt/.rtf`), PowerPoint to PDF (`.ppt/.pptx/.odp`), Excel to PDF (`.xls/.xlsx/.ods/.csv`), HTML / URL to PDF |
| **Convert from PDF** | PDF to JPG (Standard/High/Max, auto-ZIP) | PDF to Word (`.docx`), PDF to PowerPoint (`.pptx` with editable text boxes over artwork), PDF to Excel (`.xlsx` table extraction + text fallback), PDF to PDF/A-2b |
| **Edit & Mark Up** | Watermark, Page numbers, Sign PDF, Add text to PDF | — |
| **Optimize & Protect** | Compress (quick, offline image-based) | Compress PDF (Ghostscript `screen`/`ebook`/`printer`, or built-in image downsampling), Protect PDF (256-bit AES), Unlock PDF, Redact PDF (custom terms + email/phone/Aadhaar/PAN), Repair PDF (pikepdf with PyMuPDF fallback for truncated PDFs) |
| **Smart Tools** | — | OCR PDF (Tesseract: English, Hindi, Tamil), Compare PDF (word-level diff highlights + report page), Summarizer (extractive sentence scoring), Translate PDF (layout-preserving across 21 languages via LibreTranslate) |

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | Vanilla HTML5, CSS3, ES6+ JavaScript, `pdf-lib`, `pdf.js`, `JSZip`, Phosphor Icons, Service Worker (`sw.js`), Web App Manifest |
| **Backend API** | Python 3.12, FastAPI, Uvicorn, Starlette `BackgroundTask`, `python-multipart` |
| **Document Engines** | PyMuPDF (`fitz`), LibreOffice (Writer/Impress/Calc), Ghostscript, `pikepdf`, Tesseract (`eng`, `hin`, `tam`), `pdf2docx`, `python-pptx`, `openpyxl`, WeasyPrint |
| **Testing** | `pytest`, `httpx` (`TestClient`), `reportlab` (backend); Node.js + `jsdom` + `pdf-lib` + `jszip` (browser tools) |
| **Deployment** | Docker (`python:3.12-slim`), Render Blueprint (`render.yaml`), Vercel static + serverless health check (`vercel.json`, `api/health.py`) |

---

## Project Structure

```text
kiln-b/
├── index.html                 # App shell, theme bootstrap, dialogs, keyboard-accessible UI
├── style.css                  # Responsive layout, light/dark themes, kiln animation, thumbnail & slider UI
├── app.js                     # 30-tool catalog, 13 client-side pipelines, thumbnails, compare slider & chaining
├── config.js                  # Engine API URL config (overridden dynamically when self-hosted)
├── sw.js                      # Offline-capable PWA Service Worker
├── manifest.webmanifest       # PWA install metadata
├── vercel.json                # Security headers & service worker cache policy
├── render.yaml                # One-click Render Docker Blueprint
├── api/
│   └── health.py              # Vercel serverless health endpoint
├── backend/
│   ├── main.py                # FastAPI app, concurrency/size guards, core CLI pipelines
│   ├── extra.py               # PDF/A, Excel/PPT export, SSRF-guarded HTML2PDF, Redact, Compare, Summary, Translate
│   ├── Dockerfile             # Production container with LibreOffice, Ghostscript, Tesseract
│   ├── requirements.txt       # Runtime Python dependencies
│   ├── requirements-dev.txt   # Test dependencies (pytest, httpx, reportlab)
│   ├── run-local.bat          # Windows one-click local launcher
│   ├── run-local.sh           # macOS/Linux local launcher
│   └── test_main.py           # Backend API & security regression tests
└── tests/
    └── browser-tools.test.js  # jsdom end-to-end tests executing real browser tools on real PDFs
```

---

## Quick Start

### 1. Run Locally (Unified Site + Engine)
1. Install **Python 3.10+**.
2. Run `backend/run-local.bat` (Windows) or `sh backend/run-local.sh` (macOS/Linux).
3. Open **http://127.0.0.1:8001** — FastAPI serves the frontend and connects `/config.js` automatically.

> **What works with nothing but `pip install`:** every tool except PDF/A and Translate. Word (`.docx`), Excel (`.xlsx`/`.csv`) and PowerPoint (`.pptx`) to PDF use built-in converters (text, tables and pictures; fonts and layout are simplified). Compress uses built-in image downsampling. Protect, Unlock and Repair use `pikepdf`. HTML to PDF uses PyMuPDF if WeasyPrint's libraries are missing.
>
> **Optional, for best results:** install **LibreOffice** (exact Office layout, plus `.doc/.odt/.rtf/.xls/.ppt`), **Ghostscript** (stronger compression, PDF/A) and **Tesseract** (OCR; add the `hin` and `tam` language data for Hindi and Tamil). On Windows, `run-local.bat` offers to install all three with `winget`; the engine finds them in their normal folders without touching PATH. `Translate PDF` needs a LibreTranslate server in `TRANSLATE_URL`.

### 2. Run with Docker (Full System Dependencies Included)
```bash
docker build -f backend/Dockerfile -t kiln .
docker run -p 8001:8000 kiln
```
Then open **http://localhost:8001**.

### 3. Deploy to Cloud
- **Single-Service (Render):** Connect the repo on Render via **New > Blueprint** using [`render.yaml`](render.yaml).
- **Split Frontend + Engine (e.g. Vercel + Render):** Deploy the root static files to Vercel (security headers configured in [`vercel.json`](vercel.json)), set `window.KILN_API` in [`config.js`](config.js) to your engine URL, and configure `ALLOWED_ORIGINS` on the engine.

### Environment Variables

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `MAX_MB` | `25` | Maximum upload size per file (MB) |
| `MAX_JOBS` | `2` | Conversions running at once |
| `MAX_QUEUE` / `QUEUE_WAIT` | `10` / `60` | Requests allowed to wait for a worker, and how many seconds they wait before a 503 |
| `JOB_TIMEOUT` | `300` | Seconds before a conversion is given up (504) |
| `RATE_PER_MIN` | `20` | Conversions per IP per minute (429 above this) |
| `IP_JOBS` | `2` | Conversions per IP at the same time |
| `MAX_PAGES` / `MAX_OCR_PAGES` | `300` / `40` | Page limits for PDF tools and for OCR |
| `TRUST_PROXY` | off (`1` in Docker) | Read the real client IP from `X-Forwarded-For`. Set **only** behind a proxy you trust (Render, Cloudflare); otherwise people can fake IPs |
| `ALLOWED_ORIGINS` | none (same-site only) | Comma-separated origins allowed to call the engine from another domain, e.g. `https://kiln.example.com` |
| `CONTACT_EMAIL` | empty | Shown on the Privacy and Terms pages. **Set this before going public** |
| `ADMIN_TOKEN` | empty | Enables `GET /metrics` (send header `X-Admin-Token`): counts of conversions by tool and result |
| `SENTRY_DSN` | empty | Optional error tracking (`pip install sentry-sdk`); no personal data is sent |
| `TRANSLATE_URL` / `TRANSLATE_KEY` | empty | LibreTranslate-compatible server for Translate PDF |

### Monitoring
- **Uptime alerts:** point a free monitor (UptimeRobot, Better Stack) at `https://your-site/health`.
- **Usage:** `curl -H "X-Admin-Token: ..." https://your-site/metrics`. Logs record only tool, result and duration, never file names or contents.
- **Errors:** set `SENTRY_DSN`.

--- | :--- | :--- |
| `MAX_MB` | `25` | Maximum upload size per file (MB) |
| `MAX_JOBS` | `2` | Maximum concurrent engine conversions before returning HTTP `503` |
| `ALLOWED_ORIGINS` | `*` | Comma-separated CORS origins for split deployments |
| `TRANSLATE_URL` | `""` | Base URL of a LibreTranslate-compatible API |
| `TRANSLATE_KEY` | `""` | Optional API key for `TRANSLATE_URL` |

---

## Automated Tests

**Backend API, security & conversion suite (`pytest`):**
```bash
cd backend
pip install -r requirements.txt -r requirements-dev.txt
pytest -q
```
Covers endpoint validation, upload size limits (`413`), semaphore backpressure (`503`), SSRF IP/protocol blocking on `html2pdf`, real text removal in `redact`, truncated-PDF recovery in `repair`, word-diff `compare`, table extraction in `pdf2xls`, editable slide export in `pdf2ppt`, and conditional roundtrip tests for Ghostscript, LibreOffice and Tesseract.

**Client-side PDF tools suite (`Node.js` + `jsdom`):**
```bash
npm i --no-save jsdom pdf-lib jszip
node tests/browser-tools.test.js   # requires qpdf for encrypted-PDF rejection test
```
Executes the real `app.js` tool pipelines against generated PDFs in `jsdom` (merge, split/ZIP, remove, organize, rotate, crop, watermark, numbering, sign, edit text, page-range parsing, HTML escaping, and encrypted/invalid PDF handling).
