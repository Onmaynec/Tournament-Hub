FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl build-essential \
    && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml README.md ./
COPY src ./src
COPY apps ./apps
COPY migrations ./migrations
COPY alembic.ini ./
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir .
RUN useradd --create-home --uid 10001 tournament && chown -R tournament:tournament /app
USER tournament
CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
