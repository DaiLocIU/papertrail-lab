import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from gemini_store import GeminiStore


STORE = "fileSearchStores/test-store"
DOCUMENT = STORE + "/documents/article-123"
OTHER = "fileSearchStores/other/documents/article-123"


class GeminiStoreTest(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.store = GeminiStore(self.client, STORE)
        self.upload = self.client.file_search_stores.upload_to_file_search_store
        self.documents = self.client.file_search_stores.documents
        self.done = SimpleNamespace(
            done=True, error=None, response=SimpleNamespace(document_name=DOCUMENT)
        )
        self.upload.return_value = self.done
        self.active = SimpleNamespace(name=DOCUMENT, state="STATE_ACTIVE")
        self.documents.get.return_value = self.active

    def send(self):
        return self.store.upload(Path("article.md"), display_name="article-en-us.md")

    @patch("gemini_store.time.sleep")
    def test_waits_for_operation_and_indexing(self, sleep):
        pending = SimpleNamespace(done=False)
        self.upload.return_value = pending
        self.client.operations.get.return_value = self.done
        self.documents.get.side_effect = [
            SimpleNamespace(name=DOCUMENT, state="STATE_PENDING"),
            self.active,
        ]
        self.assertEqual(self.send(), DOCUMENT)
        self.upload.assert_called_once_with(
            file_search_store_name=STORE,
            file="article.md",
            config={"display_name": "article-en-us.md", "mime_type": "text/markdown"},
        )
        self.client.operations.get.assert_called_once_with(pending)
        self.assertEqual(self.documents.get.call_args_list, [call(name=DOCUMENT)] * 2)
        self.assertEqual(sleep.call_count, 2)

    def test_failed_or_missing_operation_result_is_not_success(self):
        for result in (
            SimpleNamespace(done=True, error={"code": 500}, response=self.done.response),
            SimpleNamespace(done=True, error=None, response=None),
        ):
            with self.subTest(result=result), self.assertRaises(RuntimeError):
                self.upload.return_value = result
                self.send()
        self.documents.get.assert_not_called()

    def test_does_not_accept_an_unusable_or_mismatched_document(self):
        for name, state in ((DOCUMENT, "STATE_FAILED"), (DOCUMENT, None), (OTHER, "STATE_ACTIVE")):
            with self.subTest(name=name, state=state), self.assertRaises(RuntimeError):
                self.documents.get.return_value = SimpleNamespace(name=name, state=state)
                self.send()
        self.documents.delete.assert_not_called()

    @patch("gemini_store.time.sleep")
    @patch("gemini_store.time.monotonic", side_effect=[10, 11, 310])
    def test_one_deadline_for_upload_and_indexing(self, clock, sleep):
        self.upload.return_value = SimpleNamespace(done=False)
        self.client.operations.get.return_value = self.done
        self.documents.get.return_value = SimpleNamespace(name=DOCUMENT, state="STATE_PENDING")
        with self.assertRaises(TimeoutError):
            self.send()
        sleep.assert_called_once_with(2)
        self.upload.assert_called_once()

    def test_invalid_or_foreign_document_cannot_be_accepted_or_deleted(self):
        for name in (None, "", "article", OTHER, STORE + "/documents/../other"):
            with self.subTest(name=name):
                self.done.response.document_name = name
                with self.assertRaises(ValueError):
                    self.send()
                with self.assertRaises(ValueError):
                    self.store.delete(name)
        self.documents.get.assert_not_called()
        self.documents.delete.assert_not_called()

    def test_delete_is_idempotent_only_for_not_found(self):
        failure = RuntimeError()
        failure.code = 404
        self.documents.delete.side_effect = failure
        self.store.delete(DOCUMENT)
        self.documents.delete.assert_called_once_with(name=DOCUMENT, config={"force": True})
        failure.code = 403
        with self.assertRaises(RuntimeError):
            self.store.delete(DOCUMENT)


if __name__ == "__main__":
    unittest.main()
