FROM node:24-bookworm-slim AS frontend-build

WORKDIR /build/frontend

COPY frontend/package*.json ./

RUN npm ci --no-audit --no-fund

COPY frontend/ ./

ENV VITE_API_BASE_URL=""

RUN npm run build


FROM python:3.11-slim AS runtime

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV APP_ENV=production
ENV PORT=8080

COPY backend/requirements.txt /app/requirements.txt

RUN pip install --no-cache-dir -r /app/requirements.txt

COPY backend/ /app/backend/
COPY deployment/ /app/deployment/
COPY supabase/ /app/supabase/
COPY scripts/ /app/scripts/

COPY --from=frontend-build /build/frontend/dist /app/frontend/dist

RUN useradd --create-home tomato && chown -R tomato:tomato /app

USER tomato

EXPOSE 8080

CMD ["python", "-m", "deployment.start"]