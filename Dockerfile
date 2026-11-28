FROM python:3.12-slim
WORKDIR /app
RUN groupadd --gid 10001 controlia && useradd --uid 10001 --gid 10001 --no-create-home controlia && mkdir -p /app/data /app/backups && chown -R 10001:10001 /app
COPY --chown=10001:10001 . /app
USER 10001:10001
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CONTROLIA_DB=/app/data/controlia.sqlite3
EXPOSE 8080
CMD ["python","server.py","--port","8080"]
