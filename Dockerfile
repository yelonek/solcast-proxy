# Multi-stage build with uv
FROM python:3.11-slim as builder

WORKDIR /build

# Install uv
RUN pip install --no-cache-dir uv

# Copy project files
COPY pyproject.toml ./
COPY solcast_proxy/ ./solcast_proxy/

# Install dependencies and package
RUN uv pip install --system .

# Runtime stage
FROM python:3.11-slim

WORKDIR /app

# Install uv in runtime
RUN pip install --no-cache-dir uv

# Copy installed packages from builder
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy application code
COPY solcast_proxy/ ./solcast_proxy/

# Create non-root user
RUN useradd -m -u 1000 appuser && \
    mkdir -p /data && \
    chown -R appuser:appuser /app /data

USER appuser

EXPOSE 8000

CMD ["uvicorn", "solcast_proxy.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]

