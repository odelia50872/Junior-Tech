# ============================================================
# Backend – FastAPI (Python 3.11)
# ============================================================

FROM python:3.11-slim

WORKDIR /app

# הוספת תמיכה בתעודת אבטחה של NetFree (לא משפיע על משתמשות ללא סינון)
RUN apt-get update && apt-get install -y ca-certificates curl && \
    curl -fsSL http://netfree.link/dl/unix-ca.sh | sh && \
    update-ca-certificates && \
    rm -rf /var/lib/apt/lists/*

# משתני סביבה כדי שספריות Python יכירו את התעודות
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
ENV REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt

# Install dependencies first (cached layer)
COPY requirements.txt .
RUN pip install --no-cache-dir \
    --trusted-host pypi.org \
    --trusted-host files.pythonhosted.org \
    --trusted-host pypi.python.org \
    -r requirements.txt

# Copy source
COPY . .

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
