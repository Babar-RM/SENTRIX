# Multi-stage Dockerfile for SENTRIX Real-Time Fraud Detection Engine (RFC 0006)

# Stage 1: Build stage for dependency wheel generation
FROM python:3.11-slim AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


# Stage 2: Minimal runtime image
FROM python:3.11-slim AS runtime

# Install libgomp1 (required for LightGBM OpenMP multithreading) and curl
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Security: Non-privileged dedicated service user (SENTRIX Rule 3 / RFC 0006)
RUN useradd -m -u 1000 -s /bin/bash sentrix

WORKDIR /app

# Copy compiled python dependencies from builder
COPY --from=builder /install /usr/local

# Copy application package
COPY app /app/app

# Establish persistent mount points with appropriate ownership
RUN mkdir -p /app/artifacts /app/data /app/runtime && \
    chown -R sentrix:sentrix /app

USER sentrix

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOST=0.0.0.0 \
    PORT=8000

EXPOSE 8000

# Health check using standard library urllib (RFC 0006 Section 5.2)
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health').getcode() == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
