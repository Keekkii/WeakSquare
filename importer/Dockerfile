# Build context is the repository root (see docker-compose.yml), so the
# importer can reuse the API's Mongo client and index definitions (app.db).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTEST_ADDOPTS="-p no:cacheprovider"

WORKDIR /srv

COPY importer/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY api/app ./app
COPY importer ./importer

CMD ["python", "-m", "importer.import_pgn", "--help"]
