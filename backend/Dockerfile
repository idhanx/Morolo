FROM python:3.11-slim

# All OCR language packs are installed so OCR_LANGUAGES can change without a rebuild.
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl poppler-utils tesseract-ocr \
        tesseract-ocr-ben tesseract-ocr-guj tesseract-ocr-hin tesseract-ocr-kan \
        tesseract-ocr-mal tesseract-ocr-mar tesseract-ocr-ori tesseract-ocr-pan \
        tesseract-ocr-tam tesseract-ocr-tel tesseract-ocr-urd \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONPATH=/workspace PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /workspace

COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock

COPY . backend/
RUN useradd --create-home --uid 1000 morolo && mkdir storage && chown morolo storage
USER morolo

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=10s --start-period=60s --retries=5 \
    CMD curl -fsS http://localhost:8000/health || exit 1

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
