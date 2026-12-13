"""Read public OptiSigns Help Center articles by ID and by paginated listing."""
import json
import re
import unicodedata
from dataclasses import dataclass
from urllib.error import HTTPError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

BASE = "https://support.optisigns.com"
LOCALE = "en-us"
SAMPLE_ID = 360051014713
SLUG = "how-to-use-youtube-with-optisigns"
SOURCE = f"{BASE}/hc/{LOCALE}/articles/{SAMPLE_ID}-How-to-Use-YouTube-with-OptiSigns"
API = f"{BASE}/api/v2/help_center/{LOCALE}/articles"


@dataclass(frozen=True)
class Article:
    article_id: int
    locale: str
    title: str
    body: str
    url: str

    @property
    def key(self):
        return self.article_id, self.locale

    @property
    def filename(self):
        if self.key == (SAMPLE_ID, LOCALE):
            return SLUG + ".md"
        route = unquote(urlsplit(self.url).path).rstrip("/").rsplit("/", 1)[-1]
        prefix = f"{self.article_id}-"
        label = route[len(prefix):] if route.startswith(prefix) else self.title
        label = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode()
        slug = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:140].rstrip("-")
        return f"{slug or self.article_id}.md"


def fetch(url):
    request = Request(url, headers={"User-Agent": "PapertrailLab/0.2 (Help Center evaluation)"})
    with urlopen(request, timeout=20) as response:
        return response.read()


class ZendeskSource:
    def __init__(self, fetch_bytes=fetch):
        self.fetch = fetch_bytes

    def _article(self, raw):
        return Article(int(raw["id"]), LOCALE, raw["title"], raw["body"], raw["html_url"])

    def _sample(self):
        try:
            return self._article(json.loads(self.fetch(f"{API}/{SAMPLE_ID}.json"))["article"])
        except HTTPError as error:
            if error.code not in {401, 403, 404}:
                raise
        page = BeautifulSoup(self.fetch(SOURCE), "html.parser")
        article = page.select_one(".article-body, [itemprop=articleBody]")
        title = page.select_one("main h1, article h1, h1")
        if title is None or article is None:
            raise ValueError("Cannot identify title and article body")
        return Article(SAMPLE_ID, LOCALE, title.get_text(" ", strip=True), str(article), SOURCE)

    def articles(self, limit):
        sample = self._sample()
        yield sample
        seen = {sample.key}
        if limit == 1:
            return
        url = f"{API}.json?page%5Bsize%5D=50"
        pages = set()
        while url and len(seen) < limit:
            if url in pages:
                raise ValueError("Zendesk pagination cursor repeated")
            pages.add(url)
            page = json.loads(self.fetch(url))
            for raw in page["articles"]:
                article = self._article(raw)
                if article.key in seen:
                    continue
                seen.add(article.key)
                yield article
                if len(seen) == limit:
                    return
            link = (page.get("links") or {}).get("next") or page.get("next_page")
            if not link:
                return
            url = urljoin(url, link)
            if urlsplit(url).scheme != "https" or urlsplit(url).netloc != urlsplit(BASE).netloc:
                raise ValueError("Unexpected Zendesk pagination host")
