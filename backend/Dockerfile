FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-writer libreoffice-impress libreoffice-calc \
    ghostscript qpdf tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-tam \
    fonts-liberation fonts-dejavu-core fonts-noto-core libpango-1.0-0 libpangoft2-1.0-0 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/main.py backend/extra.py .
COPY index.html style.css app.js sw.js config.js manifest.webmanifest icon-192.png icon-512.png site/
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
