
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && mkdir /app/data && chown 10001:10001 /app/data

COPY main.py sync.py sync_state.py markdown_cleaner.py zendesk_source.py gemini_store.py ./
USER 10001:10001
CMD ["python", "main.py", "--sync", "--limit", "30"]
