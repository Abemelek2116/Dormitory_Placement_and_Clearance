# =========================================
# STAGE 1: Build React frontend
# =========================================

FROM node:22-bookworm-slim AS frontend-build

WORKDIR /app/frontend

COPY frontend/package.json frontend/package-lock.json ./

RUN npm ci

COPY frontend/ ./

# React files will be served through Django /static/.
RUN npm run build -- --base=/static/


# =========================================
# STAGE 2: Django production server
# =========================================

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

ENV DJANGO_SETTINGS_MODULE=config.settings.production

WORKDIR /app

# Install Python dependencies.
COPY backend/requirements.txt /tmp/requirements.txt

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r /tmp/requirements.txt

# Copy Django application.
COPY backend/ /app/backend/

# Copy the compiled React application.
COPY --from=frontend-build /app/frontend/dist/ /app/frontend/dist/

WORKDIR /app/backend

# Ensure Python can find the Django apps package.
ENV PYTHONPATH="/app/backend"

# Verify that the application package exists in the image.
RUN test -f /app/backend/apps/__init__.py \
    && python -c "import apps; print('Apps package found:', apps.__file__)"

# Collect static files during image building.

# Collect static files during image building.
# These are temporary build-only settings, not live secrets.
RUN DJANGO_SECRET_KEY="build-only-placeholder" \
    DJANGO_DEBUG="false" \
    DJANGO_ALLOWED_HOSTS="localhost" \
    DJANGO_CSRF_TRUSTED_ORIGINS="https://localhost" \
    DATABASE_URL="postgresql://build:build@127.0.0.1:5432/build" \
    python manage.py collectstatic --noinput

EXPOSE 8000

# Apply outstanding migrations and start Gunicorn.
CMD ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 1 --threads 4 --timeout 120 --access-logfile - --error-logfile -"]
