# syntax=docker/dockerfile:1
# The invoice app (and, with another command, the mock accounting API). The AI model is not in this image: it is 3.3 GB and
# belongs to the Ollama container, see docker-compose.yml. Works on Intel/AMD and on ARM (Apple chips).

# -- 1. The screen, built from its source so that it cannot be older than the code
FROM node:24-slim@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8 AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# -- 2. Python packages, exactly the versions the project was measured with. All have ready-made builds, so no compiler.
FROM python:3.14-slim@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e AS packages
WORKDIR /build
COPY docker/requirements.lock .
# The last step: the OCR package may fetch its models when first used, and the container must not need the internet for it
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --disable-pip-version-check --only-binary=:all: -r requirements.lock \
    && /opt/venv/bin/python -c "from rapidocr import RapidOCR; RapidOCR()"

# -- 3. What runs
FROM python:3.14-slim@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e
LABEL org.opencontainers.image.title="Invoice intake" \
      org.opencontainers.image.source="https://github.com/RH-NAYM/po-ai-engineer-assesment"
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY --from=packages /opt/venv /opt/venv
COPY accounting_api.py ./
COPY app/ app/
COPY invoices/ invoices/
COPY recorded/ recorded/
COPY --from=web /web/dist web/dist
# The program only ever writes to data/. An empty Docker volume takes over this folder's owner, so no root is needed later.
RUN useradd --uid 1000 --create-home app && mkdir data && chown app:app data
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --start-interval=2s --retries=3 \
    CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/invoices', timeout=4)"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--log-level", "warning"]
