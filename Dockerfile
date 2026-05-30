FROM python:3.12-slim

LABEL maintainer="Judith Salas — UAX Cryptography 2025/26"
LABEL description="CryptoChain Analyzer Dashboard · Bitcoin live metrics"

WORKDIR /app

# Install system deps (curl for healthcheck, no-install-recommends keeps image small)
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first to leverage Docker layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy app
COPY . .

EXPOSE 8501

# Streamlit needs PYTHONUNBUFFERED for proper log streaming
ENV PYTHONUNBUFFERED=1 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHERUSAGESTATS=false \
    STREAMLIT_SERVER_ENABLECORS=false

# Healthcheck — Streamlit exposes /_stcore/health
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl --fail http://localhost:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0"]
