# The interface is already built into backend/zubda/static, so Python is all this needs.
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend

# Results and downloaded models live on one volume, so they survive a new container.
ENV PYTHONUTF8=1 PYTHONUNBUFFERED=1 \
    ZUBDA_HOST=0.0.0.0 ZUBDA_DATA_DIR=/data HF_HOME=/data/models
RUN useradd --create-home zubda && mkdir /data && chown zubda /data
USER zubda
VOLUME /data

WORKDIR /app/backend
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD \
    ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]
CMD ["python", "-m", "zubda", "serve"]
