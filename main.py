"""Daily job: scrape articles -> Markdown -> upload only new/changed ones to Gemini.

Run once and exit: exit code 0 on success, 1 on a fatal error.
"""

import hashlib
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from google import genai

import uploader
from converter import slugify, to_markdown
from scraper import fetch_articles

OUT_DIR = Path("out")
ARTICLES_DIR = OUT_DIR / "articles"

log = logging.getLogger("main")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def run() -> dict:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set (see .env.sample)")
    limit = int(os.getenv("LIMIT") or 0) or None

    client = genai.Client(api_key=api_key)
    store = uploader.get_or_create_store(client, os.getenv("FILE_SEARCH_STORE") or None)
    log.info("Using store %s", store)

    articles = fetch_articles(limit=limit)
    remote = uploader.list_remote(client, store)
    log.info("Store currently has %d article documents", len(remote))

    ARTICLES_DIR.mkdir(parents=True, exist_ok=True)
    counts = {"added": 0, "updated": 0, "skipped": 0, "failed": 0}
    chunks = 0

    for article in articles:
        article_id = str(article["id"])
        slug = slugify(article)
        md = to_markdown(article)
        content_hash = sha256(md)
        path = ARTICLES_DIR / f"{slug}.md"
        path.write_text(md, encoding="utf-8")

        existing = remote.get(article_id)
        if existing and existing["hash"] == content_hash:
            counts["skipped"] += 1
            continue

        action = "updated" if existing else "added"
        try:
            # Upload first, then delete the old version: if the upload fails the
            # old document stays searchable and the next run retries.
            uploader.upload(client, store, str(path), article_id, content_hash, slug)
            if existing:
                uploader.delete(client, existing["doc_name"])
        except Exception as e:  # one bad article must not stop the job
            counts["failed"] += 1
            log.error("Failed to %s %s: %s", action[:-1], slug, e)
            continue
        counts[action] += 1
        chunks += uploader.estimate_chunks(md)
        log.info("%s %s", action, slug)

    return {
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "store": store,
        "articles_seen": len(articles),
        **counts,
        "files_embedded": counts["added"] + counts["updated"],
        "chunks_embedded_estimate": chunks,
    }


def main() -> int:
    load_dotenv()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stdout,
    )
    for noisy in ("httpx", "httpx2", "google_genai"):  # silence per-request logs
        logging.getLogger(noisy).setLevel(logging.WARNING)
    try:
        summary = run()
    except Exception:
        log.exception("Job failed")
        return 1

    OUT_DIR.mkdir(exist_ok=True)
    (OUT_DIR / "last_run.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    log.info(
        "Done: added=%d updated=%d skipped=%d failed=%d | embedded %d files, ~%d chunks",
        summary["added"], summary["updated"], summary["skipped"], summary["failed"],
        summary["files_embedded"], summary["chunks_embedded_estimate"],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
