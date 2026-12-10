FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PORT=8000

WORKDIR /app

COPY pyproject.toml ./
COPY src ./src

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir fastapi uvicorn

EXPOSE 8000

# Single worker keeps per-session in-memory state unified across all requests.
CMD ["sh", "-c", "uvicorn nightwatch.app:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
