"""One-shot Help Center scrape or Gemini index sync."""
import argparse
import json
import os
import re
import sys
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

from markdown_cleaner import render_article
from sync import RunReport, sync_articles
from sync_state import SyncState
from zendesk_source import ZendeskSource


def log_error(run_id, stage, error):
    status = getattr(error, "code", None)
    status = status if isinstance(status, int) else None
    print(json.dumps({"run_id": run_id, "stage": stage,
                      "error_type": type(error).__name__, "status": status}), file=sys.stderr)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--scrape-only", action="store_true", help="Default; does not call Gemini")
    mode.add_argument("--sync", action="store_true", help="Update a configured Gemini File Search store")
    cli.add_argument("--limit", type=int, default=1)
    cli.add_argument("--output-dir", type=Path, default=Path("data/articles"))
    cli.add_argument("--state-db", type=Path, default=Path("data/sync.sqlite3"))
    args = cli.parse_args()
    if args.limit < 1:
        cli.error("--limit must be at least 1")

    state = None
    index = None
    try:
        if args.sync:
            key = os.getenv("GEMINI_API_KEY")
            store_name = os.getenv("GEMINI_FILE_SEARCH_STORE", "")
            if not key or not re.fullmatch(r"fileSearchStores/[A-Za-z0-9_-]+", store_name):
                print("Set GEMINI_API_KEY and GEMINI_FILE_SEARCH_STORE=fileSearchStores/…", file=sys.stderr)
                report = RunReport(str(uuid4()), failed=1)
                print(json.dumps(asdict(report)))
                return 1
            from google import genai
            from gemini_store import GeminiStore

            index = GeminiStore(genai.Client(api_key=key), store_name)
            state = SyncState(args.state_db, store_name)
        report = sync_articles(ZendeskSource(), render_article, index, state,
                               args.output_dir, args.limit, log_error)
    except Exception as error:
        report = RunReport(str(uuid4()), failed=1)
        log_error(report.run_id, "startup", error)
    finally:
        if state is not None:
            state.close()
    print(json.dumps(asdict(report)))
    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
