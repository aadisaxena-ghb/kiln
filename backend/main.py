"""Kiln engine (B): Office to PDF, compress, protect, unlock, repair, PDF to Word, OCR."""
import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Optional

import extra
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask

MAX_MB = int(os.getenv("MAX_MB", "25"))
MAX_JOBS = int(os.getenv("MAX_JOBS", "2"))
ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",")]
JOBS = threading.BoundedSemaphore(MAX_JOBS)

app = FastAPI(title="Kiln engine")
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET", "POST"], allow_headers=["*"])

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


def exe(*names):
    """First program found on PATH (handles Windows names like gswin64c)."""
    return next((p for n in names if (p := shutil.which(n))), names[0])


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
        run([exe("gs", "gswin64c", "gswin32c"), "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.5", f"-dPDFSETTINGS={GS.get(level, '/ebook')}",
             "-dNOPAUSE", "-dQUIET", "-dBATCH", "-dSAFER", f"-sOutputFile={out}", str(src)], work, 120)
    elif tool == "protect":
        run(["qpdf", "--encrypt", password, password, "256", "--", str(src), str(out)], work, 120, ok=(0, 3))
    elif tool == "unlock":
        run(["qpdf", f"--password={password}", "--decrypt", str(src), str(out)], work, 120, ok=(0, 3))
    elif tool == "repair":
        try:
            run(["qpdf", str(src), str(out)], work, 120, ok=(0, 3))
        except HTTPException:
            extra.repair_fitz(src, out)  # qpdf cannot rebuild a file with no trailer (cut-off downloads); PyMuPDF can
    elif tool == "pdf2word":
        out = work / "output.docx"
        run([sys.executable, "-c", PDF2DOCX, str(src), str(out)], work, 240)
    elif tool == "ocr":
        run(["ocrmypdf", "--skip-text", "--quiet", "-l", lang, str(src), str(out)], work, 280)
    else:
        out = work / "input.pdf"
        run([exe("soffice", "libreoffice", r"C:\Program Files\LibreOffice\program\soffice.exe"),
             f"-env:UserInstallation={(work / 'lo').as_uri()}", "--headless",
             "--convert-to", "pdf", "--outdir", str(work), str(src)], work, 180)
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
    if not JOBS.acquire(blocking=False):
        raise HTTPException(503, "The engine is busy right now. Try again in a minute.")
    work = Path(tempfile.mkdtemp(prefix="kiln-"))
    try:
        src = work / f"input{ext}"
        src.write_bytes(data)
        opt = {"terms": terms[:5000], "auto": auto, "url": url[:2000], "length": length, "to": to}
        if tool == "compare":
            opt["src2"] = work / "input2.pdf"
            opt["src2"].write_bytes(data2)
        out = await asyncio.to_thread(process, tool, src, work, level, password, lang, opt)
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
if SITE:
    @app.get("/config.js")
    def config_js():
        return Response("window.KILN_API = location.origin;", media_type="text/javascript", headers={"Cache-Control": "no-cache"})

    app.mount("/", StaticFiles(directory=SITE, html=True), name="site")
