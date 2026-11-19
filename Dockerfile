# AI Career Helper - production image (used by both the web and the code-check containers)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System packages: tesseract is used for image OCR from Phase 2 onwards.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt
# Headless Chromium + its system libraries for workshop registration (Phase 5).
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN python -m playwright install --with-deps chromium && chmod -R a+rx /ms-playwright

# The Tailwind CSS is pre-built and committed (app/static/css/tailwind.css), so no Node here.
COPY . .

# Run as an unprivileged user. /run/sandbox holds the Unix socket of the isolated code-check
# container (see docker-compose.yml).
RUN useradd --create-home appuser \
    && mkdir -p /app/uploads /app/data /run/sandbox \
    && chown -R appuser /app /run/sandbox
USER appuser

EXPOSE 8000
# Apply migrations, seed the taxonomy (idempotent), then serve.
CMD ["sh", "-c", "alembic upgrade head && python -m scripts.seed && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
