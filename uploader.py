"""Gemini File Search store: create, list, upload and delete documents."""

import logging
import math
import time

from google import genai
from google.genai import errors

STORE_DISPLAY_NAME = "kb-sync-store"

# Chunking: help-center articles are short, step-by-step how-tos.
# ~400 tokens holds one "How to..." section; 60 tokens (~15%) overlap keeps a
# step from being cut in half at a chunk boundary.
MAX_TOKENS_PER_CHUNK = 400
MAX_OVERLAP_TOKENS = 60

POLL_SECONDS = 2
POLL_TIMEOUT = 300  # max seconds to wait for one document to be indexed
MAX_RETRIES = 5     # free tier rate limits (429) / transient 5xx

log = logging.getLogger(__name__)


def estimate_chunks(text: str) -> int:
    """Rough chunk count (the API doesn't report it). ~4 characters per token."""
    tokens = max(1, len(text) // 4)
    step = MAX_TOKENS_PER_CHUNK - MAX_OVERLAP_TOKENS
    return max(1, math.ceil((tokens - MAX_OVERLAP_TOKENS) / step))


def _with_retry(fn, *args, **kwargs):
    """Call fn, retrying with exponential backoff on 429 / 5xx errors."""
    for attempt in range(MAX_RETRIES):
        try:
            return fn(*args, **kwargs)
        except errors.APIError as e:
            retryable = e.code == 429 or (e.code or 0) >= 500
            if not retryable or attempt == MAX_RETRIES - 1:
                raise
            wait = 2 ** (attempt + 1)
            log.warning("API error %s (%s), retrying in %ss", e.code, e.message, wait)
            time.sleep(wait)


def get_or_create_store(client: genai.Client, store_name: str | None) -> str:
    """Return the store name; create a new store when none is configured."""
    if store_name:
        _with_retry(client.file_search_stores.get, name=store_name)  # fail fast if wrong
        return store_name
    store = _with_retry(
        client.file_search_stores.create, config={"display_name": STORE_DISPLAY_NAME}
    )
    log.warning("Created new store %s - set FILE_SEARCH_STORE=%s", store.name, store.name)
    return store.name


def _meta(doc, key: str) -> str | None:
    for m in doc.custom_metadata or []:
        if m.key == key:
            return m.string_value
    return None


def list_remote(client: genai.Client, store: str) -> dict[str, dict]:
    """Map article_id -> {"doc_name", "hash"} for documents already in the store."""
    remote: dict[str, dict] = {}
    pager = _with_retry(
        client.file_search_stores.documents.list, parent=store, config={"page_size": 20}
    )
    for doc in pager:
        article_id = _meta(doc, "article_id")
        if not article_id:
            continue
        if article_id in remote:  # leftover duplicate (e.g. crashed run): drop it
            log.warning("Duplicate document for article %s, deleting %s", article_id, doc.name)
            delete(client, doc.name)
            continue
        remote[article_id] = {"doc_name": doc.name, "hash": _meta(doc, "content_hash")}
    return remote


def upload(client: genai.Client, store: str, path: str, article_id: str,
           content_hash: str, display_name: str) -> str:
    """Upload one Markdown file, wait until indexed, return the document name."""
    op = _with_retry(
        client.file_search_stores.upload_to_file_search_store,
        file=path,
        file_search_store_name=store,
        config={
            "display_name": display_name,
            "mime_type": "text/markdown",
            "custom_metadata": [
                {"key": "article_id", "string_value": article_id},
                {"key": "content_hash", "string_value": content_hash},
            ],
            "chunking_config": {
                "white_space_config": {
                    "max_tokens_per_chunk": MAX_TOKENS_PER_CHUNK,
                    "max_overlap_tokens": MAX_OVERLAP_TOKENS,
                }
            },
        },
    )
    deadline = time.time() + POLL_TIMEOUT
    while not op.done:
        if time.time() > deadline:
            raise TimeoutError(f"Indexing timed out for {path}")
        time.sleep(POLL_SECONDS)
        op = _with_retry(client.operations.get, op)
    if op.error:
        raise RuntimeError(f"Indexing failed for {path}: {op.error}")
    return op.response.document_name if op.response else ""


def delete(client: genai.Client, doc_name: str) -> None:
    """Delete a document and its chunks (force=True is required when it has chunks)."""
    _with_retry(
        client.file_search_stores.documents.delete, name=doc_name, config={"force": True}
    )
