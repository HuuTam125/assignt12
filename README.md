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
python scraper.py 40   # fetch 40 articles and print a preview
```
