# Speech-output service: AI4Bharat Indic-TTS (FastPitch + HiFi-GAN) for Hindi, Bengali and English, on CPU.
# Build from the repository root:   docker build -f tts/Dockerfile -t bolo-tts .
# Run with a persistent volume or disk at /models, so the checkpoints (~1.5 GB per language) download once.
# Needs about 3 GB of memory for three languages. Set TTS_API_KEY when other hosts can reach it.
FROM python:3.12-slim
ENV PIP_DEFAULT_TIMEOUT=120 PIP_RETRIES=5 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TTS_HOME=/models/tts TTS_DEVICE=cpu
WORKDIR /srv
COPY tts/requirements.txt tts/
# a compiler only for this step: coqui-tts's monotonic-alignment-search has no prebuilt wheel on some platforms
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
 && pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch>=2.4" "torchaudio>=2.4" \
 && pip install --no-cache-dir -r tts/requirements.txt \
 && apt-get purge -y build-essential && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*
COPY tts tts
EXPOSE 8766
CMD ["sh", "-c", "uvicorn tts.server:app --host 0.0.0.0 --port ${PORT:-8766}"]
