@echo off
cd /d %~dp0
if not exist .venv ( python -m venv .venv )
call .venv\Scripts\activate
pip install fastapi uvicorn python-multipart pdf2docx pymupdf python-pptx openpyxl
pip install weasyprint
echo.
echo Kiln is starting. Open http://127.0.0.1:8001 in your browser (close this window to stop it)
uvicorn main:app --port 8001
pause
