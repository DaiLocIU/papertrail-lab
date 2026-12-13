# Papertrail Lab
One-article proof of concept: fetch the public YouTube help article and save clean Markdown with its original URL. No API key is needed at this stage.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v
.venv/bin/python main.py
```

Expected output: `data/articles/how-to-use-youtube-with-optisigns.md`.

Next: ingest this one file into Gemini File Search via the API, verify the answer and citation, then extend to at least 30 articles and add daily delta sync. None of those steps are implemented yet.
