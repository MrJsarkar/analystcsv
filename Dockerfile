# ── Build Stage ──────────────────────────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /app
COPY requirements.txt .

RUN pip install --no-cache-dir --user -r requirements.txt

# ── Runtime Stage ────────────────────────────────────────────────────────────
FROM python:3.11-slim

# Create non-root user for security
RUN groupadd -r analyst && useradd -r -g analyst analyst

WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /root/.local /home/analyst/.local
ENV PATH=/home/analyst/.local/bin:$PATH

# Copy application files
COPY app.py sort_csv.py ./
COPY sample_data.csv ./

# Fix ownership
RUN chown -R analyst:analyst /app /home/analyst

USER analyst

# Streamlit config for headless / no telemetry
ENV STREAMLIT_SERVER_HEADLESS=true
ENV STREAMLIT_SERVER_PORT=8501
ENV STREAMLIT_SERVER_ADDRESS=0.0.0.0
ENV STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
ENV STREAMLIT_SERVER_ENABLE_CORS=false
ENV STREAMLIT_SERVER_ENABLE_XSRF_PROTECTION=true

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')" || exit 1

CMD ["streamlit", "run", "app.py"]
