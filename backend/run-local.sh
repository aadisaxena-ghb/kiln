#!/bin/sh
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt || pip install -q fastapi uvicorn python-multipart pdf2docx pymupdf python-pptx openpyxl pikepdf mammoth
for p in soffice gs tesseract; do command -v $p >/dev/null || echo "Optional: install $p for the best Office/PDF-A/OCR results (built-in converters are used meanwhile)."; done
echo "Kiln is starting. Open http://127.0.0.1:8001 in your browser (Ctrl+C to stop)"
uvicorn main:app --port 8001
