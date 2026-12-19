@echo off
cd /d %~dp0
if not exist .venv ( python -m venv .venv )
call .venv\Scripts\activate
pip install -q -r requirements.txt
if errorlevel 1 pip install -q fastapi uvicorn python-multipart pdf2docx pymupdf python-pptx openpyxl pikepdf mammoth
echo.
echo Everything works with the built-in converters. For the best Word/Excel/PowerPoint results,
echo PDF/A and OCR, Kiln can also use LibreOffice, Ghostscript and Tesseract (free, installed by winget).
set "LO=%ProgramFiles%\LibreOffice\program\soffice.exe"
if not exist "%LO%" (
  choice /m "Install LibreOffice, Ghostscript and Tesseract now"
  if not errorlevel 2 (
    winget install -e --id TheDocumentFoundation.LibreOffice
    winget install -e --id ArtifexSoftware.GhostScript
    winget install -e --id UB-Mannheim.TesseractOCR
  )
)
echo.
echo Kiln is starting. Open http://127.0.0.1:8001 in your browser (close this window to stop it)
uvicorn main:app --port 8001
pause
