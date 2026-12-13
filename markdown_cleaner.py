"""Translate the article body, not the surrounding website, to Markdown."""
from bs4 import BeautifulSoup
from markdownify import markdownify


def clean_html(body):
    article = BeautifulSoup(body, "html.parser")
    for node in article.select("script, style, nav, .advertisement, [role=navigation]"):
        node.decompose()
    return markdownify(str(article), heading_style="ATX", bullets="-").strip()


def render_article(article):
    body = clean_html(article.body)
    if not body:
        raise ValueError("Empty article body")
    return f"# {article.title}\n\nArticle URL: {article.url}\n\n{body}\n"
