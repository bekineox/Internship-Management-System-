# syntax=docker/dockerfile:1
# Multi-stage image for the AMU Internship Management System.
#   frontend-build : compiles the React/Vite app
#   backend-dev    : Django dev server used by docker-compose.yml
#   runtime        : production image (Gunicorn + WhiteNoise serving the built SPA)

# ---------------------------------------------------------------------------
FROM node:24-alpine AS frontend-build
WORKDIR /app/frontend

COPY src/frontend/package.json src/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY src/frontend/ ./
ARG VITE_API_BASE_URL=/api
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
RUN npm run build

# ---------------------------------------------------------------------------
FROM python:3.13-slim AS backend-dev
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

COPY src/backend/requirements/ ./requirements/
RUN pip install --no-cache-dir -r requirements/development.txt

COPY src/backend/ ./
EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]

# ---------------------------------------------------------------------------
FROM python:3.13-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8000
WORKDIR /app

RUN groupadd --system app \
    && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app

COPY src/backend/requirements/ ./requirements/
RUN pip install --no-cache-dir -r requirements/production.txt

COPY --chown=app:app src/backend/ ./
COPY --chown=app:app --from=frontend-build /app/frontend/dist ./frontend_dist
COPY --chown=app:app docker/entrypoint.sh /usr/local/bin/ims-entrypoint
RUN chmod +x /usr/local/bin/ims-entrypoint \
    && mkdir -p /app/media /app/staticfiles \
    && chown -R app:app /app/media /app/staticfiles

USER app
EXPOSE 8000

ENTRYPOINT ["ims-entrypoint"]
CMD ["gunicorn", "config.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "3", \
     "--timeout", "60", \
     "--access-logfile", "-", \
     "--error-logfile", "-"]
