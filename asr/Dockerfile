# Speech-recognition service: AI4Bharat IndicConformer (Hindi, Bengali) + faster-whisper (English), on CPU.
# Build from the repository root:   docker build -f asr/Dockerfile -t bolo-asr .
# Run with HF_TOKEN (the IndicConformer model is gated) and a persistent volume or disk at /models, so the ~4 GB of
# models download once. Needs about 5 GB of memory. Set ASR_API_KEY when other hosts can reach it.
FROM python:3.12-slim
ENV PIP_DEFAULT_TIMEOUT=120 PIP_RETRIES=5 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HOME=/models/huggingface ASR_ENGLISH_DOWNLOAD=1
WORKDIR /srv
COPY asr/requirements.txt asr/requirements-english.txt asr/
# CPU-only PyTorch first, so pip never pulls the multi-GB CUDA build
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch>=2.4" "torchaudio>=2.4" \
 && pip install --no-cache-dir -r asr/requirements.txt -r asr/requirements-english.txt
COPY asr asr
EXPOSE 8765
CMD ["sh", "-c", "uvicorn asr.server:app --host 0.0.0.0 --port ${PORT:-8765}"]
