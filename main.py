"""Fetch one OptiSigns Help Center article as clean Markdown."""
import argparse
import json
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup
from markdownify import markdownify

BASE = "https://support.optisigns.com"
ARTICLE_ID = 360051014713
SLUG = "how-to-use-youtube-with-optisigns"
SOURCE = f"{BASE}/hc/en-us/articles/{ARTICLE_ID}-How-to-Use-YouTube-with-OptiSigns"


def fetch(url):
    request = Request(url, headers={"User-Agent": "PapertrailLab/0.1 (Help Center evaluation)"})
    with urlopen(request, timeout=20) as response:
        return response.read()


def fetch_article():
    endpoint = f"{BASE}/api/v2/help_center/en-us/articles/{ARTICLE_ID}.json"
    try:
        record = json.loads(fetch(endpoint))["article"]
        if record.get("id") == ARTICLE_ID and record.get("body") and record.get("title"):
            return record["title"], record["body"], record.get("html_url") or SOURCE, "zendesk_api"
    except (URLError, ValueError, KeyError):
        pass
    page = BeautifulSoup(fetch(SOURCE), "html.parser")
    article = page.select_one(".article-body, [itemprop=articleBody]")
    title = page.select_one("main h1, article h1, h1")
    if title is None or article is None:
        raise ValueError("Cannot identify title and article body")
    return title.get_text(" ", strip=True), str(article), SOURCE, "help_center_html"


def clean_html(body):
    article = BeautifulSoup(body, "html.parser")
    for node in article.select("script, style, nav, .advertisement, [role=navigation]"):
        node.decompose()
    return markdownify(str(article), heading_style="ATX", bullets="-").strip()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output-dir", type=Path, default=Path("data/articles"))
    args = cli.parse_args()
    title, body, source, method = fetch_article()
    markdown = clean_html(body)
    if len(markdown) < 100:
        raise ValueError("Article response unexpectedly short; no file written")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    destination = args.output_dir / f"{SLUG}.md"
    destination.write_text(f"# {title}\n\nArticle URL: {source}\n\n{markdown}\n", encoding="utf-8")
    print(f"Fetched 1 article via {method}: {destination}")


if __name__ == "__main__":
    try:
        main()
    except (URLError, OSError, ValueError) as exc:
        print(f"Scrape failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
