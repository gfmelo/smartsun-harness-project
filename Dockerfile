# Imagem base com versão fixa: a WSL de validação e a VPS montam exatamente a mesma.
FROM python:3.12.16-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HF_HOME=/dados/cache FASTEMBED_CACHE_PATH=/dados/cache/fastembed \
    FOTON_BANCO=/dados/foton.db FOTON_HOST=0.0.0.0 FOTON_PORTA=8000

WORKDIR /app
# Dependências travadas (versão e hash) em deploy/requirements.lock. Para atualizar:
#   uv pip compile pyproject.toml --python-version 3.12 --python-platform x86_64-unknown-linux-gnu \
#     --generate-hashes --no-header -o deploy/requirements.lock
COPY deploy/requirements.lock ./
RUN pip install --no-cache-dir --require-hashes -r requirements.lock
COPY pyproject.toml README.md ./
COPY src ./src
COPY scripts ./scripts
RUN pip install --no-cache-dir --no-deps . && useradd -r -u 1000 foton && mkdir -p /dados && chown foton /dados

USER foton
VOLUME ["/dados"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/saude')" || exit 1
CMD ["foton", "servir"]
