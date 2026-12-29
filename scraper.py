"""Fetch help-center articles from the public Zendesk Help Center API."""

import logging

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE_URL = "https://support.optisigns.com"
ARTICLES_URL = f"{BASE_URL}/api/v2/help_center/en-us/articles.json"
PAGE_SIZE = 100
TIMEOUT = 30  # seconds

log = logging.getLogger(__name__)


def _session() -> requests.Session:
    """HTTP session that retries on rate limits (429) and server errors (5xx)."""
    retry = Retry(
        total=5,
        backoff_factor=1,  # 1s, 2s, 4s, ...
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        respect_retry_after_header=True,
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers["User-Agent"] = "kb-sync/1.0"
    return session


def fetch_articles(limit: int | None = None) -> list[dict]:
    """Return published articles (raw dicts from the API), following pagination.

    `limit` stops early once that many articles are collected (handy for dev).
    """
    session = _session()
    url: str | None = f"{ARTICLES_URL}?per_page={PAGE_SIZE}"
    articles: list[dict] = []

    while url:
        resp = session.get(url, timeout=TIMEOUT)
        resp.raise_for_status()
        data = resp.json()

        for article in data.get("articles", []):
            if article.get("draft") or not article.get("body"):
                continue
            articles.append(article)
            if limit and len(articles) >= limit:
                log.info("Fetched %d articles (limit reached)", len(articles))
                return articles

        log.info("Fetched page %s/%s", data.get("page"), data.get("page_count"))
        url = data.get("next_page")

    log.info("Fetched %d articles in total", len(articles))
    return articles


if __name__ == "__main__":
    # Quick manual check: python scraper.py [limit]
    import sys

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    n = int(sys.argv[1]) if len(sys.argv) > 1 else None
    items = fetch_articles(limit=n)
    for a in items[:5]:
        print(f"- [{a['id']}] {a['title']} (updated {a['updated_at']})")
    print(f"Total: {len(items)} articles")
