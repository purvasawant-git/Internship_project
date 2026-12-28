FROM python:3.11-slim

# Prevent Python from buffering stdout/stderr and writing .pyc files
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HEADLESS=true \
    NON_INTERACTIVE=true \
    PYTHONPATH=/app

WORKDIR /app

# 1. Install system dependencies required by Playwright/Chromium
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# 2. Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 3. Install Playwright Chromium browser and OS dependencies
RUN playwright install --with-deps chromium

# 4. Copy project code and data directories
COPY config.py .
COPY app/ ./app/
COPY Data/ ./Data/

# 5. Ensure runtime directories exist
RUN mkdir -p /app/logs /app/Data/Result /app/Data/Violation_Reports /app/Data/GPS_Distance

# 6. Default entrypoint executes main orchestrator
ENTRYPOINT ["python", "app/main.py"]