FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    WHISPER_MODEL=tiny.en \
    WHISPER_DEVICE=auto \
    WHISPER_COMPUTE_TYPE=auto \
    WHISPER_CPU_THREADS=2 \
    WHISPER_BATCH_SIZE=0 \
    DUB_CONCURRENCY=2 \
    TAMIL_TTS_RATE=+5% \
    MAX_UPLOAD_MB=1024 \
    MAX_AUDIO_UPLOAD_MB=1024 \
    TEMP_DIR=/tmp/jesus-translator

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

EXPOSE 10000
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
