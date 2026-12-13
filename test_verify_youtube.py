import hashlib
import unittest
from types import SimpleNamespace as Record
from unittest.mock import Mock

from verify_youtube import MODEL, SYSTEM_PROMPT, VerificationError, verify
from zendesk_source import SOURCE

STORE = "fileSearchStores/test"
NAME = STORE + "/documents/youtube"
MARKDOWN = f"# YouTube\n\nArticle URL: {SOURCE}\n\nUse the YouTube app.".encode()


class VerifyYouTubeTest(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.checkpoint = (hashlib.sha256(MARKDOWN).hexdigest(), NAME)
        self.document = Record(name=NAME, state="STATE_ACTIVE", display_name="youtube-abc.md")
        self.client.file_search_stores.documents.get.return_value = self.document
        self.citation = Record(type="file_citation", document_uri=NAME, file_name="youtube-abc.md")
        self.block = Record(type="text", text=f"- Open the YouTube app.\nArticle URL: {SOURCE}",
                            annotations=[self.citation])
        self.client.interactions.create.return_value = Record(
            status="completed", steps=[Record(type="model_output", content=[self.block])]
        )

    def run_check(self):
        return verify(self.client, STORE, MODEL, self.checkpoint, MARKDOWN)

    def test_requires_actual_file_search_and_preserves_the_answer(self):
        result = self.run_check()
        self.client.interactions.create.assert_called_once_with(
            model=MODEL, input="How do I add a YouTube video?", system_instruction=SYSTEM_PROMPT,
            tools=[{"type": "file_search", "file_search_store_names": [STORE]}], store=False,
        )
        self.assertEqual(result["file_citation"], NAME)
        self.assertEqual(result["answer"], f"- Open the YouTube app.\n\nArticle URL: {SOURCE}")

    def test_accepts_file_name_when_no_resource_uri_is_returned(self):
        self.citation.document_uri = None
        result = self.run_check()
        self.assertEqual(result["article_url"], SOURCE)
        self.assertEqual(result["file_citation"], self.document.display_name)
        self.assertEqual(result["document_name"], NAME)

    def test_refuses_missing_wrong_or_non_file_citation(self):
        for annotations in ([], [Record(type="url_citation")],
                            [Record(type="file_citation", document_uri=NAME + "-old",
                                    file_name=self.document.display_name)]):
            self.block.annotations = annotations
            with self.subTest(annotations=annotations), self.assertRaises(VerificationError):
                self.run_check()

    def test_recovers_canonical_url_from_verified_store_level_citation(self):
        self.citation.document_uri = STORE
        self.block.text = ("- Open the [YouTube app](https://example.test/wrong-app).\n"
                           "For more details: [Guide](https://example.test/wrong-guide)\n"
                           "Details: [Article URL: file.md](https://example.test/attachment)")
        result = self.run_check()
        self.assertNotIn("example.test", result["answer"])
        self.assertTrue(result["answer"].endswith(f"Article URL: {SOURCE}"))
        self.assertEqual(result["article_url_from"], "indexed_markdown")

    def test_store_only_reference_without_matching_filename_is_not_enough(self):
        self.citation.document_uri = STORE
        self.citation.file_name = "another-file.md"
        with self.assertRaises(VerificationError):
            self.run_check()

    def test_refuses_link_without_answer(self):
        self.block.text = f"Article URL: {SOURCE}"
        with self.assertRaises(VerificationError):
            self.run_check()

    def test_no_query_for_pending_document_or_stale_checkpoint(self):
        self.document.state = "STATE_PENDING"
        with self.assertRaises(VerificationError):
            self.run_check()
        self.document.state = "STATE_ACTIVE"
        self.checkpoint = ("stale", NAME)
        with self.assertRaises(VerificationError):
            self.run_check()
        self.client.interactions.create.assert_not_called()


if __name__ == "__main__":
    unittest.main()
