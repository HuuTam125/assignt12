"""Ask OptiBot a question, answered from the Gemini File Search store."""

import logging
import os
import re
import sys

from dotenv import load_dotenv
from google import genai
from google.genai import types

from uploader import _with_retry

# Required by the brief: use this system prompt verbatim.
SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.

• Tone: helpful, factual, concise.

• Only answer using the uploaded docs.

• Max 5 bullet points; else link to the doc.

• Cite up to 3 "Article URL:" lines per reply."""

# gemini-2.5-flash answered File Search queries in ~6s in our tests, while newer
# models (gemini-helium, 3.x flash) often timed out (504) or were overloaded (503).
# Override with GEMINI_MODEL if needed.
DEFAULT_MODEL = "gemini-2.5-flash"
# Without a timeout a stuck request waits forever; 60s is plenty for one answer.
REQUEST_TIMEOUT_MS = 60_000
DEFAULT_QUESTION = "How do I add a YouTube video?"
ARTICLE_URL_RE = re.compile(r"Article URL:\s*(\S+)")
ARTICLE_ID_RE = re.compile(r"^(\d+)-")
ARTICLE_BASE_URL = "https://support.optisigns.com/hc/en-us/articles"

log = logging.getLogger(__name__)


def ask(client: genai.Client, store: str, question: str, model: str) -> types.GenerateContentResponse:
    """Send one question to Gemini with the File Search tool attached."""
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=[types.Tool(file_search=types.FileSearch(file_search_store_names=[store]))],
        temperature=0.2,  # support answers should be factual, not creative
    )
    return _with_retry(client.models.generate_content, model=model, contents=question, config=config)


def sources(response: types.GenerateContentResponse) -> list[str]:
    """Unique article URLs from the chunks the model retrieved, in order."""
    found: list[str] = []
    candidates = response.candidates or []
    meta = candidates[0].grounding_metadata if candidates else None
    for chunk in (meta.grounding_chunks or []) if meta else []:
        ctx = chunk.retrieved_context
        if ctx is None:
            continue
        # Every Markdown file contains "Article URL: ..." at its top and bottom,
        # so the retrieved chunk text usually carries the real URL.
        # Chunks from the middle of an article have no URL line; their title is
        # the document display name "<article_id>-<slug>", so rebuild the URL.
        match = ARTICLE_URL_RE.search(ctx.text or "")
        id_match = ARTICLE_ID_RE.match(ctx.title or "")
        if match:
            source = match.group(1)
        elif id_match:
            source = f"{ARTICLE_BASE_URL}/{id_match.group(1)}"
        else:
            source = ctx.uri or ctx.title
        if source and source not in found:
            found.append(source)
    return found


def main() -> int:
    load_dotenv()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    api_key = os.getenv("GEMINI_API_KEY")
    store = os.getenv("FILE_SEARCH_STORE")
    if not api_key or not store:
        log.error("Set GEMINI_API_KEY and FILE_SEARCH_STORE in .env (run main.py first)")
        return 1

    question = " ".join(sys.argv[1:]) or DEFAULT_QUESTION
    model = os.getenv("GEMINI_MODEL") or DEFAULT_MODEL
    client = genai.Client(
        api_key=api_key, http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS)
    )

    try:
        response = ask(client, store, question, model)
    except Exception:
        log.exception("Request failed")
        return 1

    print(f"Q: {question}\n")
    print(response.text or "(no answer)")
    found = sources(response)
    print("\nRetrieved sources:")
    for url in found or ["(none - the answer was not grounded in the docs)"]:
        print(f"  - {url}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
