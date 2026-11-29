# --- build the frontend ---
FROM node:22-slim AS web
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
COPY languages/ /src/languages/
RUN npm run build

# --- runtime: FastAPI serves the API and the built SPA ---
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY languages ./languages
COPY demo ./demo
COPY --from=web /src/frontend/dist ./static
RUN mkdir -p /data
EXPOSE 8080
CMD ["sh", "-c", "uvicorn app.main:create_app --factory --host 0.0.0.0 --port ${PORT:-8080}"]
