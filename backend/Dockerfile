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

# NOTE: we deliberately run as root inside this container rather than
# dropping to a non-root `appuser`. An earlier version of this Dockerfile
# did `adduser appuser && chown -R appuser /app && USER appuser`, but the
# `static_files` named volume (see docker-compose.yml) is mounted at
# /app/staticfiles at container *start*, after the image's chown already
# ran at *build* time — Docker creates fresh named volumes owned by root,
# which silently overrides the chown and makes `collectstatic` fail with
# a permission error the first time the container actually runs against
# the real volume (this only shows up at runtime, not at build time,
# which is why it's easy to ship un-noticed). Running as root avoids the
# mismatch. For a real production deployment this trade-off should be
# revisited (e.g. an init container that chowns the volume once, or a
# fixed UID baked into both the image and a volume-permissions fix-up
# step) — see DECISIONS.md.

EXPOSE 8000

# entrypoint.sh runs migrations then starts gunicorn; see that file for why
# this is a shell script rather than inline CMD (needs to wait for postgres).
ENTRYPOINT ["./entrypoint.sh"]
