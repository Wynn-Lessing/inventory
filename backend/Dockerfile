FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/alembic.ini /app/alembic.ini
COPY backend/app /app/app
COPY migrations /app/migrations
COPY scripts /app/scripts
COPY templates /app/templates
COPY config /app/config
COPY tests /app/tests

RUN mkdir -p /app/storage/uploads /app/storage/exports

CMD ["sh", "-c", "python scripts/generate_templates.py --output /app/templates && alembic upgrade head && python -m app.bootstrap && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
