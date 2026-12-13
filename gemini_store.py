"""Adapter for an existing Gemini Developer API File Search store."""
import re
import time
from pathlib import Path


class GeminiStore:
    def __init__(self, client, store_name: str, *, poll_seconds=2, timeout_seconds=300):
        if not re.fullmatch(r"fileSearchStores/[A-Za-z0-9_-]+", store_name):
            raise ValueError("Expected fileSearchStores/<store-id>")
        if poll_seconds <= 0 or timeout_seconds <= 0:
            raise ValueError("Polling interval and timeout must be positive")
        self.client = client
        self.store_name = store_name
        self.poll_seconds = poll_seconds
        self.timeout_seconds = timeout_seconds

    def _check_document(self, name: str) -> None:
        # Never delete a document belonging to another store, even on replay.
        prefix = self.store_name + "/documents/"
        if not name or not re.fullmatch(re.escape(prefix) + r"[A-Za-z0-9_-]+", name):
            raise ValueError("Expected a document in the configured File Search store")

    def _wait(self, deadline: float) -> None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Gemini indexing did not finish in time")
        time.sleep(min(self.poll_seconds, remaining))

    def upload(self, markdown_path: Path, *, display_name: str) -> str:
        """Return the full document name only when all its chunks are searchable."""
        stores = self.client.file_search_stores
        operation = stores.upload_to_file_search_store(
            file_search_store_name=self.store_name,
            file=str(markdown_path),
            config={"display_name": display_name, "mime_type": "text/markdown"},
        )
        deadline = time.monotonic() + self.timeout_seconds
        while not operation.done:
            self._wait(deadline)
            operation = self.client.operations.get(operation)

        if operation.error or not operation.response:
            raise RuntimeError("Gemini upload failed or returned no response")
        name = operation.response.document_name
        self._check_document(name)

        # Upload completion alone is not proof that the replacement is usable.
        while True:
            document = stores.documents.get(name=name)
            if document.name != name:
                raise RuntimeError("Gemini returned an unexpected document")
            if document.state == "STATE_ACTIVE":
                return name
            if document.state != "STATE_PENDING":
                raise RuntimeError(f"Gemini document is not usable: {document.state}")
            self._wait(deadline)

    def delete(self, document_name: str) -> None:
        """Delete the superseded document and its chunks; retries tolerate 404."""
        self._check_document(document_name)
        try:
            self.client.file_search_stores.documents.delete(
                name=document_name, config={"force": True}
            )
        except Exception as error:
            # The injected SDK exposes the HTTP status as APIError.code.
            if getattr(error, "code", None) != 404:
                raise
