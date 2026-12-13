from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from markdown_cleaner import render_article
from sync import sync_articles
from sync_state import SyncState
from zendesk_source import Article


class Source:
    def __init__(self, body="one"):
        self.body = body

    def articles(self, limit):
        yield Article(12, "en-us", "YouTube", self.body, "https://example.test/article")


class Index:
    def __init__(self):
        self.calls = []
        self.next_id = 0
        self.fail_upload = False
        self.fail_delete = False

    def upload(self, path, *, display_name):
        self.calls.append(("upload", path.read_text()))
        if self.fail_upload:
            raise RuntimeError("upload failed")
        self.next_id += 1
        return f"doc/{self.next_id}"

    def delete(self, name):
        self.calls.append(("delete", name))
        if self.fail_delete:
            raise RuntimeError("delete failed")


class SyncTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.index = Index()

    def run_job(self, body="one", namespace="store"):
        state = SyncState(self.root / "state.sqlite3", namespace)
        try:
            return sync_articles(Source(body), render_article, self.index, state, self.root,
                                 1, lambda *_: None)
        finally:
            state.close()

    def test_checkpoint_survives_restart_and_skips_unchanged(self):
        self.assertEqual(self.run_job().added, 1)
        self.assertEqual(self.run_job().skipped, 1)
        self.assertEqual(len(self.index.calls), 1)

    def test_upload_new_before_removing_old(self):
        self.run_job()
        self.assertEqual(self.run_job("two").updated, 1)
        self.assertEqual([op for op, _ in self.index.calls], ["upload", "upload", "delete"])
        self.assertEqual(self.index.calls[-1], ("delete", "doc/1"))

    def test_failed_upload_preserves_checkpoint_and_old_remote(self):
        self.run_job()
        self.index.fail_upload = True
        self.assertEqual(self.run_job("two").failed, 1)
        self.assertNotIn(("delete", "doc/1"), self.index.calls)
        self.index.fail_upload = False
        self.assertEqual(self.run_job("two").updated, 1)

    def test_failed_delete_retries_without_second_upload(self):
        self.run_job()
        self.index.fail_delete = True
        report = self.run_job("two")
        self.assertEqual((report.updated, report.failed), (1, 1))
        self.index.fail_delete = False
        self.assertEqual(self.run_job("two").skipped, 1)
        self.assertEqual([op for op, _ in self.index.calls], ["upload", "upload", "delete", "delete"])

    def test_different_store_has_separate_state(self):
        self.run_job()
        self.assertEqual(self.run_job(namespace="other-store").added, 1)

    def test_thirty_then_zero_then_one_upload(self):
        class BatchSource:
            def __init__(self, changed=False):
                self.changed = changed

            def articles(self, limit):
                for article_id in range(limit):
                    body = "edited" if self.changed and article_id == 9 else "original"
                    yield Article(article_id, "en-us", "Question", body, f"https://example.test/{article_id}")

        checkpoint = self.root / "batch.sqlite3"
        for changed, expected in ((False, (30, 0, 0)), (False, (0, 0, 30)), (True, (0, 1, 29))):
            state = SyncState(checkpoint, "store")
            try:
                report = sync_articles(BatchSource(changed), render_article, self.index, state,
                                       self.root, 30, lambda *_: None)
            finally:
                state.close()
            self.assertEqual((report.added, report.updated, report.skipped), expected)
            self.assertEqual(report.failed, 0)

        self.assertEqual(sum(action == "upload" for action, _ in self.index.calls), 31)
        self.assertEqual(sum(action == "delete" for action, _ in self.index.calls), 1)
