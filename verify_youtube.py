"""Verify a live, cited File Search answer after a successful YouTube sync."""
import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

from sync_state import SyncState
from zendesk_source import BASE, LOCALE, SAMPLE_ID, SLUG

MODEL = "gemini-4-hydrogen"
QUESTION = "How do I add a YouTube video?"
SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.

• Tone: helpful, factual, concise.

• Only answer using the uploaded docs.

• Max 5 bullet points; else link to the doc.

• Cite up to 3 "Article URL:" lines per reply."""


class VerificationError(Exception):
    """Only fixed, safe messages from this exception are printed to stderr."""


def citation_reference(citation, document):
    if citation.type != "file_citation":
        return None
    # Google can return a store-level URI with a document display name.
    store = document.name.split("/documents/", 1)[0]
    references = [v for v in (citation.document_uri, citation.file_name)
                  if v and v.startswith("fileSearchStores/")]
    if any(v not in (store, document.name) for v in references):
        return None
    if document.name in references:
        return document.name
    if document.display_name and citation.file_name == document.display_name:
        return citation.file_name


def render_answer(answer, url):
    """Render only the citation URL resolved from the verified source."""
    lines = []
    for line in answer.splitlines():
        lower = line.lower().lstrip()
        if "article url:" in lower or (lower.startswith(("for more", "source", "reference", "see also"))
                                        and "http" in lower):
            continue
        # Keep explanatory text, but do not emit a model-generated clickable URL.
        line = re.sub(r"\[([^]\n]+)\]\(https?://[^)\s]+\)", r"\1", line)
        line = re.sub(r"<?https?://[^\s<>]+>?", "", line).rstrip()
        lines.append(line)
    body = "\n".join(lines).strip()
    if not body:
        raise VerificationError("Gemini returned a link without an answer.")
    return f"{body}\n\nArticle URL: {url}"


def verify(client, store_name, model, checkpoint, markdown):
    if not checkpoint or hashlib.sha256(markdown).hexdigest() != checkpoint[0]:
        raise VerificationError("Run --sync first: YouTube Markdown and checkpoint do not match.")
    name = checkpoint[1]
    if not re.fullmatch(re.escape(store_name) + r"/documents/[A-Za-z0-9_-]+", name):
        raise VerificationError("YouTube checkpoint belongs to another store.")

    # Read the original URL from the exact indexed Markdown, never from the model.
    prefix = f"{BASE}/hc/{LOCALE}/articles/{SAMPLE_ID}"
    source = re.search(r"^Article URL: (" + re.escape(prefix) + r"(?:-[\w-]+)?)$",
                       markdown.decode("utf-8"), re.MULTILINE)
    if not source:
        raise VerificationError("Expected original YouTube Article URL in Markdown.")
    url = source.group(1)
    document = client.file_search_stores.documents.get(name=name)
    if document.name != name or document.state != "STATE_ACTIVE":
        raise VerificationError("Expected YouTube document is not active.")

    interaction = client.interactions.create(
        model=model,
        input=QUESTION,
        system_instruction=SYSTEM_PROMPT,
        tools=[{"type": "file_search", "file_search_store_names": [store_name]}],
        store=False,
    )
    if interaction.status != "completed":
        raise VerificationError("Gemini did not complete the answer.")
    blocks = [block for step in interaction.steps or [] if step.type == "model_output"
              for block in step.content or [] if block.type == "text" and block.text]
    answer = "\n".join(block.text for block in blocks).strip()
    references = (citation_reference(c, document) for block in blocks for c in block.annotations or [])
    reference = next((ref for ref in references if ref), None)
    if not reference:
        raise VerificationError("No Gemini file_citation for the active YouTube document.")
    # The model may label an attachment URL as the article. Render the canonical
    # link from the verified indexed source, not from model-generated link text.
    return {"model": model, "question": QUESTION, "answer": render_answer(answer, url),
            "article_url": url, "article_url_from": "indexed_markdown",
            "file_citation": reference, "document_name": name, "document_state": document.state}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-db", type=Path, default=Path("data/sync.sqlite3"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/articles"))
    args = parser.parse_args()
    try:
        key = os.getenv("GEMINI_API_KEY")
        store = os.getenv("GEMINI_FILE_SEARCH_STORE", "")
        if not key or not re.fullmatch(r"fileSearchStores/[A-Za-z0-9_-]+", store):
            raise VerificationError("Set GEMINI_API_KEY and GEMINI_FILE_SEARCH_STORE.")
        path = args.output_dir / f"{SLUG}.md"
        if not args.state_db.is_file() or not path.is_file():
            raise VerificationError("Run main.py --sync --limit 1 with these data paths first.")
        state = SyncState(args.state_db, store)
        try:
            checkpoint = state.get((SAMPLE_ID, LOCALE))
        finally:
            state.close()
        from google import genai

        with genai.Client(api_key=key) as client:
            result = verify(client, store, os.getenv("GEMINI_MODEL") or MODEL,
                            checkpoint, path.read_bytes())
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except VerificationError as error:
        print(error, file=sys.stderr)
    except Exception as error:
        # Provider errors may include request headers or other sensitive data.
        code = getattr(error, "code", None)
        print(type(error).__name__, code if isinstance(code, int) else "", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
