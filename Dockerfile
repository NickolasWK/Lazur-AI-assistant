FROM python:3.10-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    LAZUR_DB_PATH=/data/labchecker.db \
    LAZUR_OLLAMA_URL=http://ollama:11434/api/chat \
    LAZUR_OLLAMA_MODEL=gemma4:e4b \
    LAZUR_OLLAMA_TIMEOUT=300 \
    LAZUR_OLLAMA_TRUST_ENV=0

RUN groupadd --gid 1000 lazur \
    && useradd --uid 1000 --gid lazur --create-home --shell /usr/sbin/nologin lazur \
    && mkdir -p /app/src/LabCheker /app/criteria /data \
    && chown -R lazur:lazur /app /data

WORKDIR /app/src/LabCheker

COPY src/LabCheker/requirements.txt ./requirements.txt
RUN python -m pip install --upgrade pip \
    && python -m pip install -r requirements.txt

COPY --chown=lazur:lazur criteria/ /app/criteria/
COPY --chown=lazur:lazur src/LabCheker/app/ /app/src/LabCheker/app/

USER lazur

VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; op = urllib.request.build_opener(urllib.request.ProxyHandler({})); op.open('http://127.0.0.1:8000/api/health', timeout=3).read()"

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
