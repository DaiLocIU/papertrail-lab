import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sync import article_path
from zendesk_source import Article


class ArticleFilenameTests(unittest.TestCase):
    def test_filename_uses_url_slug_not_title_or_query(self):
        article = Article(12, "en-us", "A different title", "", "https://example.test/articles/12-My-Article?x=1")
        self.assertEqual(article.filename, "my-article.md")

    def test_title_fallback_escapes_unusable_characters(self):
        article = Article(12, "en-us", "Écran / Menu", "", "https://example.test/articles/12")
        self.assertEqual(article.filename, "ecran-menu.md")

    def test_collision_keeps_each_file_distinct(self):
        first = Article(12, "en-us", "One", "", "https://example.test/articles/12-Demo")
        second = Article(34, "en-us", "Two", "", "https://example.test/articles/34-Demo")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            article_path(root, first).write_text(f"# One\n\nArticle URL: {first.url}\n")
            alternate = article_path(root, second)
            self.assertEqual(alternate.name, "demo-34-en-us.md")
            alternate.write_text(f"# Two\n\nArticle URL: {second.url}\n")
            self.assertEqual(article_path(root, second), alternate)
            self.assertEqual(article_path(root, first).name, "demo.md")
