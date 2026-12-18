import io
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

import extra
import main

c = TestClient(main.app)
need = lambda b: pytest.mark.skipif(not shutil.which(b), reason=f"{b} not installed")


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


def test_busy_engine_returns_503():
    held = [main.JOBS.acquire() for _ in range(main.MAX_JOBS)]
    try:
        assert post("repair", pdf()).status_code == 503
    finally:
        for _ in held:
            main.JOBS.release()


def test_protect_needs_password():
    assert post("protect", pdf()).status_code == 400


@need("qpdf")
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


@need("qpdf")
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


@need("ocrmypdf")
def test_ocr_adds_text_layer():
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (1200, 400), "white")
    ImageDraw.Draw(img).text((60, 120), "KILN OCR TEST", fill="black",
                             font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 120))
    b = io.BytesIO()
    img.save(b, "PDF", resolution=150)
    r = post("ocr", b.getvalue())
    assert r.status_code == 200
    import fitz
    assert "KILN" in fitz.open(stream=r.content, filetype="pdf")[0].get_text().upper()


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
