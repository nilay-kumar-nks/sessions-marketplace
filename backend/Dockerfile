FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN adduser --disabled-password --no-create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

# entrypoint.sh runs migrations then starts gunicorn; see that file for why
# this is a shell script rather than inline CMD (needs to wait for postgres).
ENTRYPOINT ["./entrypoint.sh"]
