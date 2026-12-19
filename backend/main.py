"""Kiln engine (B): Office to PDF, compress, protect, unlock, repair, PDF to Word, OCR."""
import asyncio
import glob
import hmac
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Optional

import extra
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask

MAX_MB = int(os.getenv("MAX_MB", "25"))
MAX_JOBS = int(os.getenv("MAX_JOBS", "2"))
QUEUE_WAIT = int(os.getenv("QUEUE_WAIT", "60"))      # seconds a request may wait for a free worker
MAX_QUEUE = int(os.getenv("MAX_QUEUE", "10"))        # requests allowed to wait; more get 503 at once
JOB_TIMEOUT = int(os.getenv("JOB_TIMEOUT", "300"))
RATE_PER_MIN = int(os.getenv("RATE_PER_MIN", "20"))  # conversions per IP per minute
IP_JOBS = int(os.getenv("IP_JOBS", "2"))             # simultaneous conversions per IP
TRUST_PROXY = os.getenv("TRUST_PROXY") == "1"        # only behind a proxy that appends the real client IP (Render, Cloudflare...)
CONTACT = os.getenv("CONTACT_EMAIL", "")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]  # empty = same-site only
JOBS = asyncio.Semaphore(MAX_JOBS)
QUEUED = [0]
HITS, ACTIVE, STATS = defaultdict(deque), defaultdict(int), Counter()
log = logging.getLogger("kiln")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
if os.getenv("SENTRY_DSN"):  # optional error tracking: pip install sentry-sdk
    try:
        import sentry_sdk
        sentry_sdk.init(dsn=os.environ["SENTRY_DSN"], send_default_pii=False, traces_sample_rate=0)
    except ImportError:
        log.warning("SENTRY_DSN is set but sentry-sdk is not installed")

# No /docs or /openapi.json: nobody needs a map of the API.
app = FastAPI(title="Kiln engine", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET", "POST"], allow_headers=["*"])
SECURITY = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "strict-origin-when-cross-origin",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()", "Strict-Transport-Security": "max-age=31536000",
            # Same policy as the <meta> tag in index.html, plus frame-ancestors (a header-only directive) and applied
            # to every response, not just the HTML page, in case a proxy or future route ever serves HTML elsewhere.
            "Content-Security-Policy": "default-src 'self'; script-src 'self' https://unpkg.com https://cdn.jsdelivr.net "
                "'sha256-NQMAizEjUYG0TB5oMhjy/dNBbLqqZkgpxH/Z5+gdp04='; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com "
                "https://unpkg.com; font-src 'self' https://fonts.gstatic.com https://unpkg.com; img-src 'self' data: blob:; "
                "connect-src 'self' https:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"}


def client_ip(request: Request):
    if TRUST_PROXY:
        if cf := request.headers.get("cf-connecting-ip"):  # set by Cloudflare itself; can't be forged through it
            return cf
        if fwd := request.headers.get("x-forwarded-for"):
            return fwd.split(",")[-1].strip()  # the last entry is the one our own proxy added; earlier ones can be forged
    return request.client.host if request.client else "?"


def check_rate(ip):
    now = time.monotonic()
    if len(HITS) > 5000:  # forget idle addresses so memory stays flat
        for k in [k for k, q in HITS.items() if not q or now - q[-1] > 60]:
            del HITS[k]
    q = HITS[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= RATE_PER_MIN:
        raise HTTPException(429, "Too many requests. Please wait a minute and try again.")
    q.append(now)


@app.middleware("http")
async def guard(request: Request, call_next):
    t0, heavy = time.monotonic(), request.method == "POST" and request.url.path.startswith("/convert/")
    ip = client_ip(request)
    if heavy:
        try:  # refuse before the upload is read, so abusers cost almost nothing
            check_rate(ip)
            n = request.headers.get("content-length", "")
            if n.isdigit() and int(n) > (2 * MAX_MB + 1) * 1024 * 1024:
                raise HTTPException(413, f"File is larger than {MAX_MB} MB")
            if ACTIVE[ip] >= IP_JOBS:
                raise HTTPException(429, "You already have files being converted. Wait for them to finish.")
        except HTTPException as e:
            STATS[(request.url.path, e.status_code)] += 1
            return JSONResponse({"detail": e.detail}, e.status_code, headers=SECURITY)
        ACTIVE[ip] += 1
    try:
        resp = await call_next(request)
    finally:
        if heavy:
            ACTIVE[ip] -= 1
            if not ACTIVE[ip]:
                del ACTIVE[ip]
    resp.headers.update(SECURITY)
    if heavy:
        resp.headers["Cache-Control"] = "no-store"
        STATS[(request.url.path, resp.status_code)] += 1
        log.info("convert tool=%s status=%s ms=%d", request.url.path.rsplit("/", 1)[-1], resp.status_code, (time.monotonic() - t0) * 1000)  # never file names or contents
    return resp


PDF = {".pdf"}
ALLOWED = {
    "word2pdf": {".doc", ".docx", ".odt", ".rtf"},
    "ppt2pdf": {".ppt", ".pptx", ".odp"},
    "xls2pdf": {".xls", ".xlsx", ".ods", ".csv"},
    "compress": PDF, "protect": PDF, "unlock": PDF, "repair": PDF, "pdf2word": PDF, "ocr": PDF,
    "pdf2a": PDF, "pdf2xls": PDF, "pdf2ppt": PDF, "redact": PDF, "compare": PDF, "summary": PDF, "translate": PDF, "html2pdf": set(),
}
OUT = {
    "pdf2word": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    "pdf2xls": ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "pdf2ppt": ("pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
    "summary": ("txt", "text/plain; charset=utf-8"),
}
GS = {"screen": "/screen", "ebook": "/ebook", "printer": "/printer"}
OCR_LANGS = {"eng", "hin", "tam", "eng+hin", "eng+tam"}
PDF2DOCX = "import sys;from pdf2docx import Converter;c=Converter(sys.argv[1]);c.convert(sys.argv[2]);c.close()"


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/metrics")
def metrics(request: Request):
    """Counts of conversions by tool and result, for you only: send header X-Admin-Token. Hidden unless ADMIN_TOKEN is set."""
    if not ADMIN_TOKEN or not hmac.compare_digest(request.headers.get("x-admin-token", ""), ADMIN_TOKEN):
        raise HTTPException(404, "Not found")
    return {"busy": MAX_JOBS - JOBS._value, "queued": QUEUED[0], "results": {f"{p} {c}": n for (p, c), n in sorted(STATS.items())}}


WIN = {"soffice": r"LibreOffice\program\soffice.exe", "tesseract": r"Tesseract-OCR\tesseract.exe", "gs": r"gs\gs*\bin\gswin64c.exe"}


def exe(*names):
    """First program found on PATH, else in its usual Windows install folder (installers rarely add themselves to PATH)."""
    if found := next((p for n in names if (p := shutil.which(n))), None):
        return found
    for base in filter(None, (os.getenv("ProgramFiles"), os.getenv("ProgramFiles(x86)"))):
        if hit := glob.glob(str(Path(base) / WIN.get(names[0], "?"))):
            return sorted(hit)[-1]
    return names[0]


def have(*names):
    return bool(shutil.which(exe(*names)))


def run(cmd, cwd, timeout, ok=(0,)):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout)
    except FileNotFoundError:
        raise HTTPException(501, f"This tool needs {Path(cmd[0]).stem} installed on the engine. See the README.")
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "The conversion took too long. Try a smaller file.")
    if p.returncode not in ok:
        if b"invalid password" in p.stderr.lower():
            raise HTTPException(401, "That password is not correct.")
        raise HTTPException(422, "This file could not be processed. Check that it opens normally. If it has a password, unlock it first.")


def process(tool, src, work, level, password, lang, opt=None):
    opt = opt or {}
    out = work / "output.pdf"
    if tool == "pdf2a":
        out = extra.pdfa(src, work, run, exe)
    elif tool == "pdf2xls":
        out = extra.pdf2xls(src, work)
    elif tool == "pdf2ppt":
        out = extra.pdf2ppt(src, work)
    elif tool == "html2pdf":
        out = extra.html2pdf(work, opt.get("url", ""))
    elif tool == "redact":
        out = extra.redact(src, work, opt.get("terms", ""), opt.get("auto", ""))
    elif tool == "compare":
        out = extra.compare(src, opt["src2"], work)
    elif tool == "summary":
        out = extra.summary(src, work, opt.get("length", "medium"))
    elif tool == "translate":
        out = extra.translate(src, work, opt.get("to", "en"))
    elif tool == "compress":
        if have("gs", "gswin64c", "gswin32c"):
            run([exe("gs", "gswin64c", "gswin32c"), "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.5", f"-dPDFSETTINGS={GS.get(level, '/ebook')}",
                 "-dNOPAUSE", "-dQUIET", "-dBATCH", "-dSAFER", f"-sOutputFile={out}", str(src)], work, 120)
        else:
            extra.compress_fitz(src, out, level)
        if out.exists() and out.stat().st_size >= src.stat().st_size:
            shutil.copyfile(src, out)  # never hand back a bigger file
    elif tool == "protect":
        extra.protect(src, out, password)
    elif tool == "unlock":
        extra.unlock(src, out, password)
    elif tool == "repair":
        extra.repair(src, out)
    elif tool == "pdf2word":
        out = work / "output.docx"
        run([sys.executable, "-c", PDF2DOCX, str(src), str(out)], work, 240)
    elif tool == "ocr":
        out = extra.ocr(src, work, lang, run, exe)
    elif have("soffice", "libreoffice"):
        out = work / "input.pdf"
        run([exe("soffice", "libreoffice"), f"-env:UserInstallation={(work / 'lo').as_uri()}", "--headless",
             "--convert-to", "pdf", "--outdir", str(work), str(src)], work, 180)
    else:
        out = extra.office_fallback(tool, src, work)
    if not out.exists():
        raise HTTPException(422, "Conversion produced no output.")
    return out


async def read_limited(f: UploadFile, limit: int) -> bytes:
    buf = bytearray()
    while chunk := await f.read(1024 * 1024):
        buf += chunk
        if len(buf) > limit:
            raise HTTPException(413, f"File is larger than {limit // (1024 * 1024)} MB")
    return bytes(buf)


@app.post("/convert/{tool}")
async def convert(tool: str, level: str = "ebook", lang: str = "eng",
                  file: Optional[UploadFile] = File(None), file2: Optional[UploadFile] = File(None),
                  password: str = Form(""), terms: str = Form(""), auto: str = Form(""), url: str = Form(""),
                  length: str = Form("medium"), to: str = Form("en")):
    if tool not in ALLOWED:
        raise HTTPException(404, "Unknown tool")
    if tool == "html2pdf":
        name, ext, data = Path("page"), ".html", b""
    else:
        if file is None:
            raise HTTPException(400, "Add a file first.")
        name = Path(file.filename or "file")
        ext = name.suffix.lower()
        if ext not in ALLOWED[tool]:
            raise HTTPException(415, f"Expected one of: {', '.join(sorted(ALLOWED[tool]))}")
        if tool == "compare" and (file2 is None or Path(file2.filename or "").suffix.lower() != ".pdf"):
            raise HTTPException(400, "Add two PDFs to compare.")
    if tool == "protect" and not password:
        raise HTTPException(400, "Choose a password first.")
    if len(password) > 128 or "\x00" in password:
        raise HTTPException(400, "That password is not allowed.")
    if tool == "ocr" and lang not in OCR_LANGS:
        raise HTTPException(400, "Unsupported language.")
    if tool != "html2pdf":
        data = await read_limited(file, MAX_MB * 1024 * 1024)
    data2 = await read_limited(file2, MAX_MB * 1024 * 1024) if tool == "compare" else b""
    if JOBS.locked() and QUEUED[0] >= MAX_QUEUE:
        raise HTTPException(503, "The engine is busy right now. Try again in a minute.")
    QUEUED[0] += 1
    try:  # wait in line (cheap: no thread) instead of failing the moment both workers are busy
        await asyncio.wait_for(JOBS.acquire(), QUEUE_WAIT)
    except asyncio.TimeoutError:
        raise HTTPException(503, "The engine is busy right now. Try again in a minute.")
    finally:
        QUEUED[0] -= 1
    work = Path(tempfile.mkdtemp(prefix="kiln-"))
    try:
        src = work / f"input{ext}"
        src.write_bytes(data)
        opt = {"terms": terms[:5000], "auto": auto, "url": url[:2000], "length": length, "to": to}
        if tool == "compare":
            opt["src2"] = work / "input2.pdf"
            opt["src2"].write_bytes(data2)
        out = await asyncio.wait_for(asyncio.to_thread(process, tool, src, work, level, password, lang, opt), JOB_TIMEOUT)
    except asyncio.TimeoutError:
        shutil.rmtree(work, ignore_errors=True)
        raise HTTPException(504, "The conversion took too long. Try a smaller file.")
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    finally:
        JOBS.release()
    suffix, mime = OUT.get(tool, ("pdf", "application/pdf"))
    return FileResponse(out, media_type=mime, filename=f"{name.stem}.{suffix}",
                        background=BackgroundTask(shutil.rmtree, work, True))


# Serve the website from the engine too, so one address does everything (no KILN_API setup).
HERE = Path(__file__).resolve().parent
SITE = next((p for p in (HERE / "site", HERE.parent) if (p / "index.html").exists()), None)
WEB = {".html", ".js", ".css", ".png", ".webmanifest", ".ico", ".svg", ".woff2"}


class Site(StaticFiles):
    """Only the flat website files. Locally the site folder is the project folder, so never expose backend/, tests or source files."""
    async def get_response(self, path, scope):
        if path not in ("", ".") and ("/" in path or Path(path).suffix.lower() not in WEB):
            raise HTTPException(404)
        return await super().get_response(path, scope)


if SITE:
    @app.get("/config.js")
    def config_js():
        return Response(f"window.KILN_API = location.origin; window.KILN_CONTACT = {json.dumps(CONTACT)};", media_type="text/javascript", headers={"Cache-Control": "no-cache"})

    app.mount("/", Site(directory=SITE, html=True), name="site")
