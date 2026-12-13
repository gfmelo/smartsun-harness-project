FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HF_HOME=/dados/cache FASTEMBED_CACHE_PATH=/dados/cache/fastembed \
    FOTON_BANCO=/dados/foton.db FOTON_HOST=0.0.0.0 FOTON_PORTA=8000

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY scripts ./scripts
RUN pip install --no-cache-dir . && useradd -r -u 1000 foton && mkdir -p /dados && chown foton /dados

USER foton
VOLUME ["/dados"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/saude')" || exit 1
CMD ["foton", "servir"]
