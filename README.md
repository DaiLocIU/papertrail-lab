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

Inspect `data/articles/how-to-use-youtube-with-optisigns.md`. Each article keeps its heading, `Article URL:`, links and code. One file per article lets us replace only the changed document. We preserve Markdown headings and let [Gemini File Search](https://ai.google.dev/gemini-api/docs/file-search#chunking-configuration) split and embed each document with its default settings; the app does not pre-split files or set chunk size or overlap.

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

**Logs:** Each run reports `run_id`, `added`, `updated`, `skipped` and `failed` as JSON on stdout; check stderr for errors. In sync mode, `added + updated` counts newly indexed or reindexed files, not chunks. The [File Search Store API](https://aistudio.google.com/api-reference/file-search/file-search-stores) exposes document counts by state, not the number of embedded chunks, so we do not report a chunk count.

**Evidence:** 30 local Markdown files; 30 skipped on repeat. Docker scrape and live Gemini indexing verified for one article. The full store sync, daily cloud log link and submission screenshot are pending.
