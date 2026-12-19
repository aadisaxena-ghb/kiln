"""More Kiln engine tools: PDF/A, PDF to Excel/PowerPoint, HTML to PDF, Redact, Compare, Summary, Translate."""
import concurrent.futures
import glob
import html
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
MAX_PAGES = int(os.getenv("MAX_PAGES", "300"))  # in-process tools cannot be killed mid-run, so bound their work up front
MAX_OCR_PAGES = int(os.getenv("MAX_OCR_PAGES", "40"))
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
    except (ImportError, OSError):  # OSError: e.g. WeasyPrint installed on Windows without its GTK libraries
        raise HTTPException(501, f"This tool needs {pkg} installed on the engine (pip install {pkg}). See the README.")


def opened(src):
    f = fitz()
    try:
        d = f.open(src)
    except Exception:
        raise HTTPException(422, "This file does not look like a valid PDF.")
    if d.needs_pass:
        raise HTTPException(422, "This PDF is password-protected. Unlock it first, then try again.")
    if d.page_count > MAX_PAGES:
        raise HTTPException(413, f"This PDF has more than {MAX_PAGES} pages. Split it first.")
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


def protect(src, out, password):
    """AES-256 via pikepdf (it bundles qpdf, so nothing else to install)."""
    pk = need("pikepdf", "pikepdf")
    try:
        with pk.open(src) as p:
            p.save(out, encryption=pk.Encryption(user=password, owner=password, R=6))
    except pk.PasswordError:
        raise HTTPException(422, "This PDF is already password-protected. Unlock it first.")
    except pk.PdfError:
        raise HTTPException(422, "This file could not be processed. Check that it opens normally.")


def unlock(src, out, password):
    pk = need("pikepdf", "pikepdf")
    try:
        with pk.open(src, password=password) as p:
            p.save(out)
    except pk.PasswordError:
        raise HTTPException(401, "That password is not correct.")
    except pk.PdfError:
        raise HTTPException(422, "This file could not be processed. Check that it opens normally.")


def repair(src, out):
    """pikepdf rebuilds broken cross-reference tables; PyMuPDF rescues cut-off files with no trailer."""
    try:
        pk = need("pikepdf", "pikepdf")
        with pk.open(src) as p:
            p.save(out)
    except Exception:
        repair_fitz(src, out)


def compress_fitz(src, out, level):
    """Ghostscript-free compression: downsample and re-encode images, then drop unused objects."""
    d = opened(src)
    dpi, q = {"screen": (72, 40), "ebook": (110, 60), "printer": (200, 80)}.get(level, (110, 60))
    d.rewrite_images(dpi_threshold=int(dpi * 1.5), dpi_target=dpi, quality=q)
    d.save(out, garbage=4, deflate=True, clean=True)


def ocr(src, work, lang, run, exe):
    """Searchable PDF with the tesseract program alone (no ocrmypdf or Ghostscript). Pages that already have text are kept as they are."""
    f = fitz()
    d = opened(src)
    tess = exe("tesseract")
    todo = [i for i, p in enumerate(d) if not p.get_text().strip()]
    if len(todo) > MAX_OCR_PAGES:
        raise HTTPException(413, f"OCR is limited to {MAX_OCR_PAGES} scanned pages at a time. Split the PDF first.")

    for i in todo:  # MuPDF is not thread safe: render here, run tesseract in parallel below
        d[i].get_pixmap(dpi=300).save(work / f"p{i}.jpg", jpg_quality=75)  # JPEG is embedded as is, so the output stays small

    def one(i):
        run([tess, str(work / f"p{i}.jpg"), str(work / f"p{i}"), "-l", lang, "pdf"], work, 120)

    with concurrent.futures.ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as ex:
        list(ex.map(one, todo))
    out_doc = f.open()
    for i in range(len(d)):
        if i in todo:
            with f.open(work / f"p{i}.pdf") as o:
                out_doc.insert_pdf(o)
        else:
            out_doc.insert_pdf(d, from_page=i, to_page=i)
    out = work / "output.pdf"
    out_doc.save(out, garbage=3, deflate=True)
    return out


def story_pdf(body, work, landscape=False):
    """HTML to paginated PDF with PyMuPDF alone. Used when LibreOffice (or WeasyPrint) is not installed."""
    f = fitz()
    out = work / "output.pdf"
    page = f.paper_rect("a4-l" if landscape else "a4")
    where = page + (40, 40, -40, -40)
    css = "body{font-family:sans-serif;font-size:10.5pt} table{border-collapse:collapse} td,th{border:1px solid #888;padding:2px 5px;font-size:9pt} img{max-width:100%}"
    story = f.Story(html=f"<html><body>{body}</body></html>", user_css=css)
    w = f.DocumentWriter(str(out))
    more = 1
    while more:
        dev = w.begin_page(page)
        more, _ = story.place(where)
        story.draw(dev)
        w.end_page()
    w.close()
    return out


def office_fallback(tool, src, work):
    need_lo = HTTPException(501, "This file type needs LibreOffice installed on the engine (the built-in converter handles .docx, .xlsx, .csv and .pptx). See the README.")
    ext = src.suffix.lower()
    if tool == "word2pdf" and ext == ".docx":
        mammoth = need("mammoth", "mammoth")
        with open(src, "rb") as fh:
            return story_pdf(mammoth.convert_to_html(fh).value, work)
    if tool == "xls2pdf" and ext in (".xlsx", ".csv"):
        if ext == ".csv":
            import csv
            sheets = {"": list(csv.reader(open(src, newline="", encoding="utf-8-sig", errors="replace")))}
        else:
            wb = need("openpyxl", "openpyxl").load_workbook(src, read_only=True, data_only=True)
            sheets = {ws.title: [["" if c is None else c for c in r] for r in ws.iter_rows(values_only=True)] for ws in wb}
        body = "".join(f"<h3>{html.escape(n)}</h3><table>" + "".join("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in r) + "</tr>" for r in rows) + "</table>"
                       for n, rows in sheets.items() if rows)
        return story_pdf(body or "<p>(empty)</p>", work, landscape=True)
    if tool == "ppt2pdf" and ext == ".pptx":
        pptx, f = need("pptx", "python-pptx"), fitz()
        prs = pptx.Presentation(src)
        doc = f.open()
        for s in prs.slides:  # text and pictures at their slide positions; backgrounds and shapes are not drawn
            page = doc.new_page(width=prs.slide_width / 12700, height=prs.slide_height / 12700)
            for sh in s.shapes:
                if sh.left is None:
                    continue
                r = f.Rect(sh.left / 12700, sh.top / 12700, (sh.left + sh.width) / 12700, (sh.top + sh.height) / 12700)
                if sh.shape_type == 13:
                    page.insert_image(r, stream=sh.image.blob)
                elif sh.has_text_frame and sh.text_frame.text.strip():
                    size = next((run.font.size.pt for p in sh.text_frame.paragraphs for run in p.runs if run.font.size), 18)
                    page.insert_htmlbox(r, "".join(f"<p>{html.escape(p.text)}</p>" for p in sh.text_frame.paragraphs), css=f"p{{font-size:{size}pt;margin:0}}")
                elif sh.has_table:
                    rows = "".join("<tr>" + "".join(f"<td>{html.escape(c.text)}</td>" for c in row.cells) + "</tr>" for row in sh.table.rows)
                    page.insert_htmlbox(r, f"<table>{rows}</table>", css="td{border:1px solid #888;font-size:12pt;padding:2px}")
        out = work / "output.pdf"
        doc.save(out, garbage=3, deflate=True)
        return out
    raise need_lo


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
    try:
        import weasyprint as wp
        from weasyprint.urls import URLFetcher
    except (ImportError, OSError):  # not installed, or its GTK libraries are missing (common on Windows)
        wp = None
    safe_url(url)
    try:  # follow redirects ourselves so none can lead to a private address
        with urllib.request.build_opener(_SafeRedirect).open(urllib.request.Request(url, headers={"User-Agent": "Kiln"}), timeout=15) as r:
            final = r.geturl()
            page = r.read(5_000_000) if wp is None else b""
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "That page could not be loaded.")
    if wp is None:  # shortcut: PyMuPDF layout ignores most CSS and external images, install WeasyPrint's libraries for full fidelity
        text = re.sub(r"(?is)<(script|style|noscript|iframe|svg)\b.*?</\1>", "", page.decode("utf-8", "replace"))
        return story_pdf(re.sub(r"(?is)^.*?<body[^>]*>", "", text), work)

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
