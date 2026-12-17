#!/bin/sh
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install fastapi uvicorn python-multipart pdf2docx pymupdf python-pptx openpyxl
pip install weasyprint || echo 'HTML to PDF is optional and was not installed.'
echo "Kiln is starting. Open http://127.0.0.1:8001 in your browser (Ctrl+C to stop)"
uvicorn main:app --port 8001
