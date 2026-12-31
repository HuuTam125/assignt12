# assignt12

Daily job that pulls help-center articles from the public Zendesk API, converts
them to clean Markdown and syncs only new/changed ones into a **Gemini File
Search** store. `ask.py` queries that store as a support bot that cites article URLs.

**Daily job logs:** https://github.com/HuuTam125/assignt12/actions/workflows/daily.yml
(each run: counts in the job summary, `last-run` artifact with Markdown + `last_run.json`)

![Bot answering "How do I add a YouTube video?" with cited article URLs](docs/screenshot.png)

## Setup & run locally

```bash
python -m venv .venv && .venv\Scripts\activate   # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.sample .env        # set GEMINI_API_KEY; leave FILE_SEARCH_STORE empty on first run

python main.py             # scrape -> Markdown -> upload delta -> log counts, exit 0
python ask.py "How do I add a YouTube video?"
python -m pytest -q        # offline unit tests
```

First run creates the store and logs its name: put it in `FILE_SEARCH_STORE`.
`LIMIT=40` speeds up development. Output goes to `out/` (`articles/*.md`, `last_run.json`).

**Docker:** `docker build -t kb-sync .` then
`docker run --rm -e GEMINI_API_KEY=... -e FILE_SEARCH_STORE=... kb-sync` (runs once, exits 0).

## How it works

| File                          | Role                                                                                                                                                           |
| ----------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `scraper.py`                  | Zendesk Help Center API, all pages, skips drafts, retries 429/5xx                                                                                              |
| `converter.py`                | HTML → Markdown: keeps headings, code blocks, tables, images; absolute links, no `?ref=`; TOC anchors fixed; iframes → links; `Article URL:` at top and bottom |
| `uploader.py`                 | File Search store: list / upload (waits for indexing) / delete, with retries                                                                                   |
| `main.py`                     | Delta sync, summary log `added / updated / skipped / failed` + ~chunks                                                                                         |
| `ask.py`                      | `gemini-2.5-flash` + File Search tool, OptiBot system prompt verbatim                                                                                          |
| `.github/workflows/daily.yml` | Cron 02:00 UTC + manual run: tests → `docker build` → `docker run`                                                                                             |

**Chunking:** Gemini chunks and embeds each file; we set white-space chunks of
**400 tokens with 60 overlap (~15%)**. Articles are short step-by-step how-tos:
400 tokens fits one section, the overlap keeps a step from being cut in half, and
the `Article URL:` line at both ends gives the bot a URL to cite. The API returns
no chunk count, so the log shows an estimate (~4 chars/token).

**Delta detection:** each document stores `article_id` and the SHA-256 of its
Markdown in `custom_metadata`. Every run compares hashes: new id → **added**;
changed → upload new, then delete old (the old copy stays searchable if the upload
fails) → **updated**; same → **skipped**. State lives in the store, so the
stateless container needs no database. The store holds all 403 articles.

## Notes & what I cut

- The bot is shown via `ask.py`, not the AI Studio UI: File Search stores are
  attached through the API. Newer models often timed out on the free tier, so
  the default is `gemini-2.5-flash` (override with `GEMINI_MODEL`).
- Articles removed from the help center are not yet deleted from the store.
- Chunk counts are estimates. Tests cover the converter and chunk math, not the
  Gemini calls in `main.py` / `ask.py`.
- One article shows a raw `<iframe>` snippet as plain text instead of a code block.
