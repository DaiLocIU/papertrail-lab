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

# Docker and Railway: run one sync with the default 30-article limit.
docker build -t papertrail-lab .
docker run --rm --env-file .env -v papertrail-data:/app/data papertrail-lab
```

The scheduled job intentionally checks up to 30 public English-language articles per run for the take-home scope. This is a job setting, not a Zendesk or Gemini limit. For a different sample size, pass `--limit N` explicitly while reusing the same store and checkpoint.

## Daily job and evidence

Railway starts the Docker command at **00:00 UTC daily (07:00 in Vietnam)**. Its volume at `/app/data` persists SQLite across runs. The checkpoint keys each article by store, ID and locale; identical Markdown hashes skip upload. A replacement is indexed before the previous version is retired.

Every run emits JSON with `run_id`, `added`, `updated`, `skipped` and `failed`. `added + updated` counts files indexed in that run; [the File Search Store API](https://aistudio.google.com/api-reference/file-search/file-search-stores) does not expose the total embedded chunk count.

- **Interactive test (AI Studio):** [Screenshot](evidence/01-ai-studio-sanity-check.png) shows the required YouTube question, correct answer and original Article URL. This session uses the Markdown file attached to the prompt; it does not query the Railway store.
- **Local API test (Postman):** [Direct request and raw response](evidence/02-gemini-api-postman-direct.png). Postman on the developer machine sent the same question as `input` to the Gemini Interactions endpoint. Google returned HTTP 200, an Article URL and File Search annotations for the indexed YouTube document. The API used the Railway store with 30 active documents. The API key is not shown. The [separate verifier JSON](evidence/02-gemini-api-result.json) also records the checked citation and canonical URL.
- **Local verification (Postman → `/verify-youtube`):** [Screenshot](evidence/03-local-verify-youtube-postman.png). This temporary localhost route ran the project’s YouTube verifier. The response shows HTTP 200, the checked file citation, and the original article URL read from the verified Markdown. This is the verifier’s output, not Gemini’s raw response or a deployed endpoint. To rerun the verification without the temporary route, use `.venv/bin/python verify_youtube.py` after running `main.py --sync --limit 1` against the same store with the same local data and SQLite checkpoint.
- **Railway:** [Last-run artifact](evidence/04-railway-last-run.txt). The first verified automatic run completed on **14 December 2026 at 07:00 Vietnam time (00:00 UTC)**: 0 added, 0 updated, 30 skipped, 0 failed. The artifact identifies that run and distinguishes it from the two manual runs on 13 December (30 added, then 30 skipped).
