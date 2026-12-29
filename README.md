# kb-sync

Scrapes help-center articles, converts them to Markdown, and syncs them to a
Gemini File Search store that powers a support chatbot. Runs as a daily job.

> Work in progress: sections for upload, chunking strategy, daily job logs and
> the assistant screenshot will be added as those parts are built.

## Setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.sample .env   # then fill in GEMINI_API_KEY
```

## Run locally

```bash
python scraper.py 40     # fetch 40 articles and print a preview
python converter.py 40   # fetch 40 articles and write articles/<slug>.md (omit number = all)
```

## Markdown cleaning

Articles come from the public Zendesk Help Center API, so the `body` is article
HTML only (no site navigation or ads). The converter then:

- keeps headings (`#` style), lists, code blocks, tables and images;
- makes every link/image absolute and strips `?ref=` tracking params;
- rewrites table-of-contents `#Anchor` links to the Markdown heading ids;
- turns one-column NOTE/TIP tables into `>` quotes and video iframes into links;
- adds `Article URL: <url>` at the top and bottom of each file so the bot can cite it.
