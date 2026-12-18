"""More Kiln engine tools: PDF/A, PDF to Excel/PowerPoint, HTML to PDF, Redact, Compare, Summary, Translate."""
import glob
import ipaddress
import json
import os
import re
import shutil
import socket
import urllib.request
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

from fastapi import HTTPException

TRANSLATE_URL = os.getenv("TRANSLATE_URL", "").rstrip("/")  # LibreTranslate-compatible, e.g. https://libretranslate.example.com
TRANSLATE_KEY = os.getenv("TRANSLATE_KEY", "")
LANGS = {"en", "hi", "ta", "bn", "mr", "gu", "te", "kn", "ml", "pa", "ur", "es", "fr", "de", "it", "pt", "ru", "ja", "ko", "zh", "ar"}
PATTERNS = {
    "email": r"[\w.+-]+@[\w-]+\.[\w.-]+",
    "phone": r"(?<!\d)(?:\+?\d{1,3}[\s-]?)?(?:\d[\s-]?){9,11}\d(?!\d)",
    "aadhaar": r"(?<!\d)\d{4}\s?\d{4}\s?\d{4}(?!\d)",
    "pan": r"\b[A-Z]{5}\d{4}[A-Z]\b",
}


def fitz():
    try:
        import pymupdf
        return pymupdf
    except ImportError:
        raise HTTPException(501, "This tool needs PyMuPDF installed on the engine (pip install pymupdf). See the README.")


def need(mod, pkg):
    try:
        return __import__(mod)
    except ImportError:
        raise HTTPException(501, f"This tool needs {pkg} installed on the engine (pip install {pkg}). See the README.")


def opened(src):
    f = fitz()
    try:
        d = f.open(src)
    except Exception:
        raise HTTPException(422, "This file does not look like a valid PDF.")
    if d.needs_pass:
        raise HTTPException(422, "This PDF is password-protected. Unlock it first, then try again.")
    return d


def pdfa(src, work, run, exe):
    """PDF/A-2b via Ghostscript with the ICC profile and definition file that ship with it."""
    gs = exe("gs", "gswin64c", "gswin32c")
    base = Path(gs).resolve().parent.parent if shutil.which(gs) else Path("/usr")
    pats = [str(base / "share/ghostscript/*/lib/PDFA_def.ps"), "/usr/share/ghostscript/*/lib/PDFA_def.ps", str(base / "lib/PDFA_def.ps"), str(base / "lib/*/PDFA_def.ps")]
    defs = next((p for pat in pats for p in glob.glob(pat)), None)
    out = work / "output.pdf"
    cmd = [gs, "-dPDFA=2", "-dBATCH", "-dNOPAUSE", "-dQUIET", "-dNOOUTERSAVE", "-dPDFACompatibilityPolicy=1",
           "-sColorConversionStrategy=RGB", "-sProcessColorModel=DeviceRGB", "-sDEVICE=pdfwrite", f"-sOutputFile={out}"]
    if defs:
        icc = next(iter(glob.glob(str(Path(defs).parent.parent / "iccprofiles/default_rgb.icc"))), None)
        text = Path(defs).read_text(errors="ignore")
        if icc:
            text = re.sub(r"\(.*?srgb\.icc\)|\(.*?default_rgb\.icc\)", "(" + icc.replace("\\", "/") + ")", text)
        custom = work / "PDFA_def.ps"
        custom.write_text(text)
        cmd.append(str(custom))
    run(cmd + [str(src)], work, 180)
    return out


def pdf2xls(src, work):
    openpyxl = need("openpyxl", "openpyxl")
    d = opened(src)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    found = rows_text = 0
    for n, page in enumerate(d, 1):
        try:
            tables = page.find_tables().tables or page.find_tables(strategy="text").tables
        except Exception:
            tables = []
        for i, t in enumerate(tables, 1):
            rows = t.extract()
            if not rows:
                continue
            found += 1
            ws = wb.create_sheet(f"P{n}" + (f"-T{i}" if len(tables) > 1 else ""))
            for r in rows:
                ws.append([("" if c is None else c.replace("\n", " ").strip()) for c in r])
    if not found:
        ws = wb.create_sheet("Text")
        for n, page in enumerate(d, 1):
            for line in page.get_text().splitlines():
                if line.strip():
                    ws.append([n, line])
                    rows_text += 1
        if not rows_text:
            raise HTTPException(422, "No tables or text found. If this is a scan, run OCR first.")
    out = work / "output.xlsx"
    wb.save(out)
    return out


def pdf2ppt(src, work):
    pptx = need("pptx", "python-pptx")
    from pptx.util import Pt, Emu
    from pptx.dml.color import RGBColor
    f = fitz()
    d = opened(src)
    prs = pptx.Presentation()
    first = d[0].rect
    prs.slide_width, prs.slide_height = Emu(int(first.width * 12700)), Emu(int(first.height * 12700))
    for i, page in enumerate(d):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        blocks = page.get_text("dict")["blocks"]
        spans = [(s, l) for b in blocks if b["type"] == 0 for l in b["lines"] for s in l["spans"] if s["text"].strip()]
        scratch = f.open(src)[i]
        for s, _ in spans:  # strip the text so it can be re-added as editable boxes over the artwork
            scratch.add_redact_annot(f.Rect(s["bbox"]))
        scratch.apply_redactions(images=f.PDF_REDACT_IMAGE_NONE, graphics=f.PDF_REDACT_LINE_ART_NONE) if spans else None
        png = work / f"p{i}.png"
        scratch.get_pixmap(dpi=130).save(png)
        slide.shapes.add_picture(str(png), 0, 0, prs.slide_width, prs.slide_height)
        for s, _ in spans:
            x0, y0, x1, y1 = s["bbox"]
            tb = slide.shapes.add_textbox(Emu(int(x0 * 12700)), Emu(int(y0 * 12700)), Emu(int((x1 - x0 + 6) * 12700)), Emu(int((y1 - y0) * 12700)))
            tf = tb.text_frame
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
            tf.word_wrap = False
            r = tf.paragraphs[0].add_run()
            r.text = s["text"]
            r.font.size = Pt(max(4, s["size"]))
            r.font.bold = bool(s["flags"] & 16)
            r.font.italic = bool(s["flags"] & 2)
            r.font.color.rgb = RGBColor((s["color"] >> 16) & 255, (s["color"] >> 8) & 255, s["color"] & 255)
        png.unlink()
    out = work / "output.pptx"
    prs.save(out)
    return out


def safe_url(url):
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise HTTPException(400, "Enter a full web address starting with http:// or https://")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError:
        raise HTTPException(422, "That address could not be reached.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise HTTPException(400, "That address is not allowed.")


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        safe_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def html2pdf(work, url):
    if not url.strip():
        raise HTTPException(400, "Enter a web address first.")
    wp = need("weasyprint", "weasyprint")
    from weasyprint.urls import URLFetcher
    safe_url(url)
    try:  # follow redirects ourselves so none can lead to a private address
        with urllib.request.build_opener(_SafeRedirect).open(urllib.request.Request(url, headers={"User-Agent": "Kiln"}), timeout=15) as r:
            final = r.geturl()
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "That page could not be loaded.")

    class Guard(URLFetcher):
        def fetch(self, u, headers=None):
            safe_url(u)
            return super().fetch(u, headers)

    out = work / "output.pdf"
    try:
        wp.HTML(url=final, url_fetcher=Guard(timeout=15, allowed_protocols=["http", "https"], allow_redirects=False)).write_pdf(out)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "That page could not be converted.")
    return out


def redact(src, work, terms, auto):
    f = fitz()
    d = opened(src)
    words = [t.strip() for t in re.split(r"[,\n]", terms) if t.strip()]
    pats = [PATTERNS[k] for k in auto.split("+") if k in PATTERNS]
    if not words and not pats:
        raise HTTPException(400, "Enter the words to remove, or choose what to find automatically.")
    hits = 0
    for page in d:
        found = []
        for w in words:
            found += page.search_for(w)
        if pats:
            text = page.get_text()
            for p in pats:
                for m in re.finditer(p, text):
                    found += page.search_for(m.group().strip())
        for r in found:
            page.add_redact_annot(r, fill=(0, 0, 0))
        hits += len(found)
        if found:
            page.apply_redactions(images=f.PDF_REDACT_IMAGE_PIXELS)
    if not hits:
        raise HTTPException(422, "Nothing matched. If this PDF is a scan, run OCR first so the text can be found.")
    out = work / "output.pdf"
    d.save(out, garbage=4, deflate=True, clean=True)
    return out


def compare(src, src2, work):
    f = fitz()
    import difflib
    a, b = opened(src), opened(src2)
    out_doc = f.open(src2)
    wa = [w[4] for p in a for w in p.get_text("words")]
    removed, added_n = [], 0
    pages = list(out_doc)
    flat = [(pi, w) for pi, p in enumerate(pages) for w in p.get_text("words")]
    wb = [w[4] for _, w in flat]
    sm = difflib.SequenceMatcher(None, wa, wb, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op in ("replace", "delete"):
            removed.append(" ".join(wa[i1:i2]))
        if op in ("replace", "insert"):
            for pi, w in flat[j1:j2]:
                pages[pi].add_highlight_annot(f.Rect(w[:4])).update()
                added_n += 1
    page = out_doc.new_page(width=595, height=842)
    lines = [f"Comparison report", f"", f"Highlighted in the new file: {added_n} added or changed words.", f"Text that was removed or changed from the old file:", ""]
    lines += [f"- {r[:300]}" for r in removed[:60]] or ["(nothing removed)"]
    page.insert_textbox(f.Rect(50, 50, 545, 792), "\n".join(lines), fontsize=10)
    out = work / "output.pdf"
    out_doc.save(out, garbage=3, deflate=True)
    return out


def summary(src, work, length):
    d = opened(src)
    text = " ".join(p.get_text() for p in d)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) < 80:
        raise HTTPException(422, "Not enough text found. If this is a scan, run OCR first.")
    sents = [s.strip() for s in re.split(r"(?<=[.!?\u0964])\s+", text) if 25 <= len(s.strip()) <= 400]
    if not sents:
        raise HTTPException(422, "Could not find sentences to summarize.")
    stop = set("the a an and or of to in on for with is are was were be been it this that as at by from not but have has had will would can could their its they them he she we you i".split())
    freq = Counter(w for s in sents for w in re.findall(r"\w+", s.lower()) if w not in stop and len(w) > 2)
    top = max(freq.values()) if freq else 1
    score = [(sum(freq[w] / top for w in re.findall(r"\w+", s.lower()) if w not in stop) / (len(s.split()) ** 0.6), i) for i, s in enumerate(sents)]
    n = {"short": 5, "medium": 10, "long": 18}.get(length, 10)
    pick = sorted(i for _, i in sorted(score, reverse=True)[:n])
    out = work / "output.txt"
    out.write_text(f"Summary of {len(d)} page(s). Key sentences from the document:\n\n" + "\n\n".join("- " + sents[i] for i in pick), encoding="utf-8")
    return out


def translate_text(text, to):
    body = json.dumps({"q": text, "source": "auto", "target": to, "format": "text", "api_key": TRANSLATE_KEY}).encode()
    req = urllib.request.Request(TRANSLATE_URL + "/translate", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())["translatedText"]


def translate(src, work, to):
    if not TRANSLATE_URL:
        raise HTTPException(501, "Translation needs a translation service. Set TRANSLATE_URL on the engine (a LibreTranslate server). See the README.")
    if to not in LANGS:
        raise HTTPException(400, "Unsupported language.")
    f = fitz()
    d = opened(src)
    for page in d:
        blocks = [b for b in page.get_text("blocks") if b[6] == 0 and b[4].strip()]
        done = []
        for b in blocks:
            try:
                done.append((f.Rect(b[:4]), translate_text(b[4].strip(), to)))
            except Exception:
                raise HTTPException(502, "The translation service did not respond. Try again.")
        for r, _ in done:
            page.add_redact_annot(r, fill=(1, 1, 1))
        if done:
            page.apply_redactions(images=f.PDF_REDACT_IMAGE_NONE, graphics=f.PDF_REDACT_LINE_ART_NONE)
        for r, t in done:
            page.insert_htmlbox(r, f"<div style='font-size:9pt'>{t.replace('&', '&amp;').replace('<', '&lt;')}</div>")
    out = work / "output.pdf"
    d.save(out, garbage=3, deflate=True)
    return out


def repair_fitz(src, out):
    import fitz
    try:
        doc = fitz.open(str(src))
        if not doc.page_count:
            raise ValueError
        doc.save(str(out), garbage=3, deflate=True)
    except Exception:
        raise HTTPException(422, "This file could not be repaired. Too much of it is missing.")
