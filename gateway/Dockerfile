FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY gateway/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app/__init__.py backend/app/config.py backend/app/schemas.py backend/app/gemma_gateway.py ./app/
COPY backend/app/engine ./app/engine
COPY backend/app/knowledge ./app/knowledge
COPY backend/app/lang ./app/lang
COPY backend/app/providers ./app/providers
COPY languages ./languages
COPY demo/scenarios ./demo/scenarios
USER 65532:65532
EXPOSE 10000
CMD ["sh", "-c", "exec uvicorn app.gemma_gateway:create_app --factory --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --limit-concurrency 32 --no-proxy-headers --no-access-log"]
