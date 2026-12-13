import unittest

from markdown_cleaner import clean_html


class MarkdownTest(unittest.TestCase):
    def test_preserves_markup_without_navigation(self):
        result = clean_html('<nav>ignore this</nav><h2>Play</h2><p><a href="../help">Guide</a></p><pre><code>npm run test</code></pre>')
        self.assertIn("## Play", result)
        self.assertIn("[Guide](../help)", result)
        self.assertIn("```\nnpm run test\n```", result)
        self.assertNotIn("ignore this", result)


if __name__ == "__main__":
    unittest.main()
