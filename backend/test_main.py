import asyncio
import io
from pathlib import Path
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

import extra
import main

c = TestClient(main.app)
need = lambda b: pytest.mark.skipif(not shutil.which(b), reason=f"{b} not installed")


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    main.HITS.clear(); main.ACTIVE.clear(); main.STATS.clear()
    monkeypatch.setattr(main, "RATE_PER_MIN", 1000)


def pdf(text="hello kiln"):
    from reportlab.pdfgen import canvas
    b = io.BytesIO()
    p = canvas.Canvas(b)
    p.drawString(72, 720, text)
    p.save()
    return b.getvalue()


def post(tool, data, name="a.pdf", **form):
    return c.post(f"/convert/{tool}", files={"file": (name, data)}, data=form)


def test_health():
    assert c.get("/health").json() == {"ok": True}


def test_unknown_tool_and_wrong_extension():
    assert post("nope", b"x").status_code == 404
    assert post("word2pdf", b"x", name="a.pdf").status_code == 415


def test_oversize_rejected(monkeypatch):
    monkeypatch.setattr(main, "MAX_MB", 0)
    assert post("repair", pdf()).status_code == 413


def test_busy_engine_returns_503_after_waiting(monkeypatch):
    monkeypatch.setattr(main, "JOBS", asyncio.Semaphore(0))
    monkeypatch.setattr(main, "QUEUE_WAIT", 0)
    assert post("repair", pdf()).status_code == 503
    monkeypatch.setattr(main, "MAX_QUEUE", 0)  # full queue is refused at once
    assert post("repair", pdf()).status_code == 503


def test_rate_limit_per_ip(monkeypatch):
    monkeypatch.setattr(main, "RATE_PER_MIN", 2)
    assert [post("repair", pdf()).status_code for _ in range(3)] == [200, 200, 429]
    assert c.get("/health").status_code == 200  # only conversions are limited


def test_per_ip_parallel_limit(monkeypatch):
    monkeypatch.setattr(main, "IP_JOBS", 1)
    main.ACTIVE["testclient"] = 1
    assert post("repair", pdf()).status_code == 429


def test_forged_forwarded_header_is_ignored_unless_proxy_trusted(monkeypatch):
    monkeypatch.setattr(main, "RATE_PER_MIN", 1)
    h = {"X-Forwarded-For": "1.1.1.1"}
    r = lambda ip: c.post("/convert/repair", files={"file": ("a.pdf", pdf())}, headers={"X-Forwarded-For": ip}).status_code
    assert [r("1.1.1.1"), r("2.2.2.2")] == [200, 429]  # not trusted: same client, so counted together
    main.HITS.clear()
    monkeypatch.setattr(main, "TRUST_PROXY", True)
    assert [r("9.9.9.9, 1.1.1.1"), r("9.9.9.9, 2.2.2.2")] == [200, 200]  # trusted: last entry is the real client


def test_huge_upload_refused_before_reading():
    r = c.post("/convert/repair", content=b"x", headers={"Content-Length": str(500 * 1024 * 1024), "Content-Type": "multipart/form-data; boundary=a"})
    assert r.status_code == 413


def test_source_files_and_docs_are_not_served():
    for u in ("/backend/main.py", "/backend/extra.py", "/render.yaml", "/README.md", "/tests/browser-tools.test.js", "/docs", "/openapi.json", "/.git/config"):
        assert c.get(u).status_code == 404, u
    for u in ("/", "/style.css", "/app.js", "/privacy.html", "/terms.html"):
        assert c.get(u).status_code == 200, u


def test_security_headers_and_no_cors_by_default():
    r = c.get("/health", headers={"Origin": "https://evil.example"})
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert "access-control-allow-origin" not in r.headers
    assert post("repair", pdf()).headers["cache-control"] == "no-store"


def test_csp_meta_tag_matches_the_inline_script_exactly():
    # the hash in both CSPs only covers THIS script text; change it and the page breaks until the hash is updated too
    import hashlib, base64, re
    page = (Path(__file__).parent.parent / "index.html").read_text()
    script = re.search(r"<script>(.*?)</script>", page).group(1)
    digest = "sha256-" + base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert digest in re.search(r'Content-Security-Policy" content="([^"]+)"', page).group(1)
    assert digest in main.SECURITY["Content-Security-Policy"]


def test_cloudflare_header_preferred_over_x_forwarded_for(monkeypatch):
    monkeypatch.setattr(main, "TRUST_PROXY", True)
    monkeypatch.setattr(main, "RATE_PER_MIN", 1)
    r = lambda ip: c.post("/convert/repair", files={"file": ("a.pdf", pdf())}, headers={"CF-Connecting-IP": ip, "X-Forwarded-For": "9.9.9.9"}).status_code
    assert [r("3.3.3.3"), r("4.4.4.4")] == [200, 200]  # different real clients, both allowed
    assert r("3.3.3.3") == 429  # same real client again, now rate-limited


def test_metrics_hidden_without_token(monkeypatch):
    assert c.get("/metrics").status_code == 404
    monkeypatch.setattr(main, "ADMIN_TOKEN", "tok")
    assert c.get("/metrics", headers={"X-Admin-Token": "bad"}).status_code == 404
    post("repair", pdf())
    m = c.get("/metrics", headers={"X-Admin-Token": "tok"}).json()
    assert m["results"]["/convert/repair 200"] == 1


def test_ocr_and_page_limits(monkeypatch):
    import pymupdf
    d = pymupdf.open()
    for _ in range(3):
        d.new_page()
    blank = d.tobytes()
    monkeypatch.setattr(extra, "MAX_OCR_PAGES", 2)
    assert post("ocr", blank).status_code == 413
    monkeypatch.setattr(extra, "MAX_PAGES", 2)
    assert post("redact", blank, terms="x").status_code == 413


def test_protect_needs_password():
    assert post("protect", pdf()).status_code == 400


def test_protect_unlock_roundtrip():
    locked = post("protect", pdf(), password="s3cret #1")
    assert locked.status_code == 200 and locked.content.startswith(b"%PDF")
    assert post("unlock", locked.content, password="wrong").status_code == 401
    ok = post("unlock", locked.content, password="s3cret #1")
    assert ok.status_code == 200 and ok.content.startswith(b"%PDF")


def test_repair_cut_off_file():
    data = pdf()
    assert post("repair", data[:-250]).status_code == 200


def test_repair_hopeless_file_is_a_clear_error():
    r = post("repair", b"%PDF-1.4 nope")
    assert r.status_code == 422 and "could not be" in r.json()["detail"]


def test_repair():
    assert post("repair", pdf()).status_code == 200


@need("gs")
def test_compress():
    r = post("compress", pdf(), level="screen")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")


@need("soffice")
def test_word_to_pdf(tmp_path):
    (tmp_path / "t.txt").write_text("hello kiln")
    subprocess.run(["soffice", "--headless", "--convert-to", "docx", "--outdir", str(tmp_path), str(tmp_path / "t.txt")],
                   capture_output=True, timeout=120)
    r = post("word2pdf", (tmp_path / "t.docx").read_bytes(), name="t.docx")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")


def test_pdf_to_word():
    r = post("pdf2word", pdf("convert me"))
    assert r.status_code == 200 and r.content[:2] == b"PK"


def test_missing_program_gives_clear_501(tmp_path):
    with pytest.raises(main.HTTPException) as e:
        main.run(["kiln-no-such-program"], tmp_path, 5)
    assert e.value.status_code == 501


def test_engine_serves_site_and_config():
    assert c.get("/").status_code == 200
    assert "location.origin" in c.get("/config.js").text


def text_of(b):
    import pymupdf
    return "".join(p.get_text() for p in pymupdf.open(stream=b, filetype="pdf"))


def table_pdf():
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
    b = io.BytesIO()
    t = Table([["Item", "Qty", "Price"], ["Tea", "2", "30"], ["Rice", "5", "90"], ["Salt", "1", "10"]], colWidths=[120, 80, 80], rowHeights=24)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 1, colors.black)]))
    SimpleDocTemplate(b).build([t])
    return b.getvalue()


def test_redact_removes_text_for_real():
    r = post("redact", pdf("secret 12345 and public"), terms="secret, 12345")
    assert r.status_code == 200
    t = text_of(r.content)
    assert "secret" not in t and "12345" not in t and "public" in t


def test_redact_auto_email_and_no_match():
    r = post("redact", pdf("mail me at a.b@x.com ok"), auto="email")
    assert r.status_code == 200 and "x.com" not in text_of(r.content)
    assert post("redact", pdf("hello"), terms="zzz").status_code == 422
    assert post("redact", pdf("hello")).status_code == 400


def test_pdf_to_excel_tables_and_text_fallback():
    import openpyxl
    r = post("pdf2xls", table_pdf())
    assert r.status_code == 200
    ws = openpyxl.load_workbook(io.BytesIO(r.content)).worksheets[0]
    assert [c.value for c in ws[2]] == ["Tea", "2", "30"]
    r = post("pdf2xls", pdf("just some words here"))
    assert r.status_code == 200 and openpyxl.load_workbook(io.BytesIO(r.content)).worksheets[0]["B1"].value == "just some words here"


def test_pdf_to_powerpoint_has_editable_text():
    from pptx import Presentation
    r = post("pdf2ppt", pdf("slide words"))
    assert r.status_code == 200
    s = Presentation(io.BytesIO(r.content)).slides[0]
    assert any("slide words" in sh.text_frame.text for sh in s.shapes if sh.has_text_frame)


def test_compare_highlights_and_reports():
    r = c.post("/convert/compare", files={"file": ("a.pdf", pdf("the cat sat")), "file2": ("b.pdf", pdf("the dog sat"))})
    assert r.status_code == 200
    t = text_of(r.content)
    assert "Comparison report" in t and "cat" in t
    assert post("compare", pdf()).status_code == 400


def test_summary_returns_text():
    from reportlab.pdfgen import canvas
    b = io.BytesIO()
    p = canvas.Canvas(b)
    for i, s in enumerate(["Kiln merges and converts documents quickly for everyone.", "The weather was pleasant during the long afternoon walk.",
                           "Kiln also protects documents with strong passwords for everyone.", "Cats sleep for many hours during the warm day."]):
        p.drawString(40, 780 - i * 20, s)
    p.save()
    r = post("summary", b.getvalue(), length="short")
    assert r.status_code == 200 and "Kiln" in r.text


def test_translate_needs_service_then_works(monkeypatch):
    assert post("translate", pdf("hello world"), to="hi").status_code == 501
    monkeypatch.setattr(extra, "TRANSLATE_URL", "http://fake")
    monkeypatch.setattr(extra, "translate_text", lambda t, to: "NAMASTE")
    r = post("translate", pdf("hello world"), to="hi")
    assert r.status_code == 200 and "NAMASTE" in text_of(r.content) and "hello" not in text_of(r.content)
    assert post("translate", pdf("x"), to="xx").status_code == 400


def test_html2pdf_blocks_private_addresses_and_bad_input():
    def go(u):
        return c.post("/convert/html2pdf", data={"url": u})
    assert go("").status_code == 400
    assert go("ftp://example.com").status_code == 400
    assert go("http://127.0.0.1:8001/").status_code == 400
    assert go("http://169.254.169.254/latest").status_code == 400


def test_html2pdf_renders_a_page(monkeypatch, tmp_path):
    import http.server, threading, functools
    (tmp_path / "p.html").write_text("<h1>Hello from page</h1>")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(extra, "safe_url", lambda u: None)
    try:
        r = c.post("/convert/html2pdf", data={"url": f"http://127.0.0.1:{srv.server_port}/p.html"})
    finally:
        srv.shutdown()
    assert r.status_code == 200 and "Hello from page" in text_of(r.content)


@need("gs")
def test_pdfa():
    r = post("pdf2a", pdf())
    assert r.status_code == 200 and b"pdfaid" in r.content


# Built-in converters: run with LibreOffice and Ghostscript hidden, as on a fresh Windows PC.
@pytest.fixture
def bare(monkeypatch):
    monkeypatch.setattr(main, "have", lambda *n: False)


def docx_bytes():
    import docx
    d = docx.Document()
    d.add_paragraph("hello docx world")
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "cellA", "cellB"
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def test_word_to_pdf_without_libreoffice(bare):
    r = post("word2pdf", docx_bytes(), name="t.docx")
    assert r.status_code == 200 and "hello docx world" in text_of(r.content) and "cellB" in text_of(r.content)
    assert post("word2pdf", b"x", name="t.doc").status_code == 501  # legacy formats really do need LibreOffice


def test_excel_and_csv_to_pdf_without_libreoffice(bare):
    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.append(["Item", "Qty"])
    wb.active.append(["Tea", 2])
    b = io.BytesIO()
    wb.save(b)
    r = post("xls2pdf", b.getvalue(), name="t.xlsx")
    assert r.status_code == 200 and "Tea" in text_of(r.content)
    assert "Rice" in text_of(post("xls2pdf", b"a,b\nRice,5\n", name="t.csv").content)


def test_powerpoint_to_pdf_without_libreoffice(bare):
    from pptx import Presentation
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[1])
    s.shapes.title.text, s.placeholders[1].text = "Slide title", "Slide body"
    b = io.BytesIO()
    prs.save(b)
    r = post("ppt2pdf", b.getvalue(), name="t.pptx")
    assert r.status_code == 200 and "Slide title" in text_of(r.content) and "Slide body" in text_of(r.content)


def test_compress_without_ghostscript_shrinks_images(bare):
    import pymupdf, os
    from PIL import Image
    raw = os.urandom(600 * 600 * 3)
    big = io.BytesIO()
    Image.frombytes("RGB", (600, 600), raw).save(big, "PNG")
    d = pymupdf.open()
    d.new_page().insert_image(pymupdf.Rect(0, 0, 200, 200), stream=big.getvalue())
    src = d.tobytes()
    r = post("compress", src, level="screen")
    assert r.status_code == 200 and len(r.content) < len(src) / 3
    small = pdf()
    assert len(post("compress", small).content) <= len(small)  # never larger than the input


@need("tesseract")
def test_ocr_with_tesseract_only(bare):
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (1200, 400), "white")
    ImageDraw.Draw(img).text((60, 120), "KILN OCR TEST", fill="black", font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 120))
    b = io.BytesIO()
    img.save(b, "PDF", resolution=150)
    r = post("ocr", b.getvalue())
    assert r.status_code == 200 and "KILN" in text_of(r.content).upper()
    assert text_of(post("ocr", pdf("already text")).content).strip() == "already text"  # text pages pass through


def test_html_to_pdf_without_weasyprint(monkeypatch, tmp_path):
    import http.server, threading, functools, sys
    (tmp_path / "p.html").write_text("<html><body><h1>Plain page</h1><script>x()</script></body></html>")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(extra, "safe_url", lambda u: None)
    monkeypatch.setitem(sys.modules, "weasyprint", None)  # makes the import fail like a Windows PC without GTK
    try:
        r = c.post("/convert/html2pdf", data={"url": f"http://127.0.0.1:{srv.server_port}/p.html"})
    finally:
        srv.shutdown()
    assert r.status_code == 200 and "Plain page" in text_of(r.content) and "x()" not in text_of(r.content)
