FROM python:3.11-slim

WORKDIR /app

# Install system dependencies for Tesseract OCR and image/PDF handling
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    poppler-utils \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend source
COPY smarteval ./smarteval

# Ensure uploads directory exists
RUN mkdir -p /app/uploads

# Default to 7860 for Hugging Face Spaces; Render/Cloud Run/Railway override $PORT automatically
ENV PORT=7860
EXPOSE 7860

CMD ["sh", "-c", "uvicorn smarteval.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
