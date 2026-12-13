# Papertrail Lab

A one-shot job that converts public OptiSigns Help Center articles to Markdown and optionally indexes them in Gemini File Search.

## Local quick start

Use Python 3.11+ (3.12 in Docker). Tests run offline. Scraping needs internet but no API key.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v
.venv/bin/python main.py                         # YouTube article only
.venv/bin/python main.py --scrape-only --limit 30
```

Inspect `data/articles/how-to-use-youtube-with-optisigns.md`. Each article keeps its heading, `Article URL:`, links and code. One file per article lets us replace just that article; [Gemini handles chunking](https://ai.google.dev/gemini-api/docs/file-search#chunking-configuration) rather than splitting files at arbitrary character offsets.

## Index changes

Set `GEMINI_API_KEY` and `GEMINI_FILE_SEARCH_STORE=fileSearchStores/<id>` for an **existing** store in your environment. For Docker, copy `.env.sample` to `.env` and fill in those two values. Choose **one** runner per store:

```sh
# Local: verify the first document, then increase the limit to 30.
.venv/bin/python main.py --sync --limit 1

# Or Docker: default is --sync --limit 30.
docker build -t papertrail-lab .
docker run --rm --env-file .env -v papertrail-data:/app/data papertrail-lab
```

SQLite tracks each store, article ID and locale in `data/sync.sqlite3`. Unchanged Markdown skips upload. For updates, confirm the new document, commit its SHA-256 and ID, then retire the old document. Schedule the container externally with persistent storage and no overlapping runs.

**Evidence:** 30 local Markdown files; 30 skipped on repeat. Docker scrape verified for one article. Live indexed file/chunk counts, daily cloud log link and a cited answer screenshot for “How do I add a YouTube video?” are pending. Each run reports `run_id`, `added`, `updated`, `skipped` and `failed` as JSON on stdout; check stderr for errors.
