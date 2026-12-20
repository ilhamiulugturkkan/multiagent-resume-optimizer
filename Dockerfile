# The API image. No secrets inside: every setting comes from the environment at run time.
FROM python:3.11.18-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# tesseract reads image-only resume pages (backend/text_extraction.py)
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

# Dependencies before the code: a code change doesn't reinstall them
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini .
COPY backend ./backend

# Root owns the code; the app runs as a user that can't change it or install anything
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin app
USER 10001

EXPOSE 8000
# Graceful shutdown: open progress streams get 20s, then close. Runs cut off by the
# platform's stop are resumed from their last checkpoint by the next container.
CMD ["uvicorn", "backend.api.app:create_app", "--factory", \
     "--host", "0.0.0.0", "--port", "8000", \
     "--no-access-log", "--no-server-header", "--timeout-graceful-shutdown", "20"]
