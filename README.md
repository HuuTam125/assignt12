# kb-sync

Scrapes help-center articles, converts them to Markdown, and syncs them to a
Gemini File Search store that powers a support chatbot. Runs as a daily job.

> Work in progress: daily job logs and the assistant screenshot will be added
> as those parts are built.

## Setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.sample .env   # then fill in GEMINI_API_KEY
```

## Run locally

```bash
python main.py           # scrape -> Markdown -> upload new/changed articles, then exit
python scraper.py 40     # (debug) fetch 40 articles and print a preview
python converter.py 40   # (debug) write articles/<slug>.md only, no upload
```

On the first run leave `FILE_SEARCH_STORE` empty: the job creates a store and logs
its name; put that name in `.env` so later runs reuse it. `LIMIT=40` speeds up dev.

Output: `out/articles/*.md` and `out/last_run.json` (counts of the last run).

## Tests

```bash
python -m pytest -q
```

Offline unit tests (fake article dicts, no API calls) for the Markdown cleaning
rules and the chunk estimate. They also run in the daily workflow before the sync.

## Docker

```bash
docker build -t kb-sync .
docker run --rm --env-file .env kb-sync   # runs one sync, exits 0
```

## Daily job

GitHub Actions ([`.github/workflows/daily.yml`](.github/workflows/daily.yml))
builds the image and runs it every day at 02:00 UTC (plus a manual
"Run workflow" button). `GEMINI_API_KEY` and `FILE_SEARCH_STORE` come from
repository secrets. Each run shows its counts in the job summary and keeps
`out/` (Markdown + `last_run.json`) as the `last-run` artifact.

**Job logs:** https://github.com/HuuTam125/assignt12/actions/workflows/daily.yml

## Ask the bot

```bash
python ask.py "How do I add a YouTube video?"
```

`ask.py` calls Gemini with the OptiBot system prompt (verbatim) and the File
Search tool pointed at our store, then prints the answer and the article URLs of
the retrieved chunks. Model is set by `GEMINI_MODEL` (default `gemini-2.5-flash`).
A script is used instead of the AI Studio UI because the docs only show File
Search stores being attached through the API.

![Assistant answering with cited article URLs](docs/screenshot.png)

## Chunking strategy

Gemini File Search does the chunking and embedding; we configure it per upload:
white-space chunks of **max 400 tokens with 60 tokens overlap** (~15%).
Help-center articles are short, step-by-step how-tos, so 400 tokens holds one
section and the overlap keeps a step from being split across chunks. Chunk counts
in the log are estimates (~4 chars/token), since the API doesn't return them.

## Delta sync (added / updated / skipped)

Each uploaded document carries `custom_metadata`: `article_id` and the SHA-256 of
its Markdown. Every run lists the store's documents and compares hashes:
new id → **added**; hash changed → upload new, then delete old → **updated**;
same hash → **skipped**. State lives in the store itself, so the job needs no
database or disk between runs.

## Markdown cleaning

Articles come from the public Zendesk Help Center API, so the `body` is article
HTML only (no site navigation or ads). The converter then:

- keeps headings (`#` style), lists, code blocks, tables and images;
- makes every link/image absolute and strips `?ref=` tracking params;
- rewrites table-of-contents `#Anchor` links to the Markdown heading ids;
- turns one-column NOTE/TIP tables into `>` quotes and video iframes into links;
- adds `Article URL: <url>` at the top and bottom of each file so the bot can cite it.
