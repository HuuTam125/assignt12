"""Convert a Zendesk article (raw API dict) into clean Markdown."""

import html
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from bs4 import BeautifulSoup
from markdownify import markdownify

BASE_URL = "https://support.optisigns.com"
HEADING_TAGS = ["h1", "h2", "h3", "h4", "h5", "h6"]


def slugify(article: dict) -> str:
    """File name (without .md) taken from the article URL.

    ".../articles/59043718910611-Mute-a-Screen" -> "59043718910611-mute-a-screen".
    The id prefix keeps names unique and stable even if the title changes.
    """
    last = article["html_url"].rstrip("/").rsplit("/", 1)[-1]
    slug = re.sub(r"[^a-z0-9]+", "-", last.lower()).strip("-")
    return slug or str(article["id"])


def heading_slug(text: str) -> str:
    """Anchor id GitHub-style renderers generate for a Markdown heading."""
    text = re.sub(r"[^\w\- ]", "", text.strip().lower())
    return text.replace(" ", "-")


def _absolute(url: str) -> str:
    """Make a link absolute and drop tracking params like ?ref=related."""
    url = url.strip()
    if url.startswith("//"):
        url = "https:" + url
    elif url.startswith("/"):
        url = BASE_URL + url
    if "ref=" in url:
        parts = urlsplit(url)
        query = [(k, v) for k, v in parse_qsl(parts.query) if k != "ref"]
        url = urlunsplit(parts._replace(query=urlencode(query)))
    return url


def _fix_in_page_links(soup: BeautifulSoup, title: str) -> None:
    """Point table-of-contents links (#Anchor) at the Markdown heading ids.

    Zendesk marks sections with empty <a name="X"></a> tags (and h_... ids on
    headings). Those disappear in Markdown, so map each one to the slug of the
    heading it belongs to and rewrite href="#X" accordingly.
    """
    seen = {heading_slug(title): 1}  # the "# Title" line we add on top
    target: dict[str, str] = {}

    for h in soup.find_all(HEADING_TAGS):
        slug = heading_slug(h.get_text())
        if slug in seen:  # duplicates get -1, -2, ... like GitHub
            seen[slug] += 1
            slug = f"{slug}-{seen[slug] - 1}"
        else:
            seen[slug] = 1
        h["data-slug"] = slug
        # Also match TOC links written from the title: "#Limitations",
        # "#AboutTheFlightData" -> "about-the-flight-data".
        target[slug] = slug
        target.setdefault(slug.replace("-", ""), slug)
        if h.get("id"):
            target[h["id"].lower()] = slug

    for a in soup.find_all("a", attrs={"name": True}):
        h = a.find_next(HEADING_TAGS)
        if h is not None:
            target[a["name"].lower()] = h["data-slug"]
        if not a.get("href"):
            a.decompose()  # empty anchor: nothing to render

    # Keys are lower-cased: source TOCs often differ only in letter case.
    for a in soup.find_all("a", href=True):
        if not a["href"].startswith("#"):
            continue
        key = html.unescape(a["href"][1:]).lower()  # "&amp;" -> "&"
        if key in target:
            a["href"] = "#" + target[key]
        else:
            a.unwrap()  # source TOC points at a section that doesn't exist: keep text only
    for h in soup.find_all(HEADING_TAGS):
        del h["data-slug"]


def _embeds_to_links(soup: BeautifulSoup) -> None:
    """Replace <iframe>/<video> (dropped by Markdown) with a plain link."""
    for tag in soup.find_all(["iframe", "video"]):
        src = tag.get("src")
        if not src and tag.find("source"):
            src = tag.find("source").get("src")
        if not src:
            tag.decompose()
            continue
        src = _absolute(src)
        label = "Video" if ("youtube" in src or tag.name == "video") else "Embedded content"
        p = soup.new_tag("p")
        link = soup.new_tag("a", href=src)
        link.string = f"{label}: {src}"
        p.append(link)
        tag.replace_with(p)


def _callout_tables_to_quotes(soup: BeautifulSoup) -> None:
    """Single-column tables are NOTE/TIP boxes, not data: render as > quotes."""
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows or any(len(r.find_all(["td", "th"], recursive=False)) != 1 for r in rows):
            continue
        quote = soup.new_tag("blockquote")
        for row in rows:
            cell = row.find(["td", "th"])
            block = soup.new_tag("p")
            for child in list(cell.contents):
                block.append(child)
            quote.append(block)
        table.replace_with(quote)


def clean_html(html: str, title: str) -> str:
    """Return cleaned HTML ready for Markdown conversion."""
    soup = BeautifulSoup(html, "html.parser")
    _fix_in_page_links(soup, title)
    _embeds_to_links(soup)
    _callout_tables_to_quotes(soup)
    for tag in soup.find_all(href=True):
        if not tag["href"].startswith("#"):
            tag["href"] = _absolute(tag["href"])
    for tag in soup.find_all(src=True):
        tag["src"] = _absolute(tag["src"])
    return str(soup)


def _tidy(text: str) -> str:
    """Whitespace cleanup on the generated Markdown."""
    text = text.replace("\xa0", " ")
    text = "\n".join(line.rstrip() for line in text.splitlines())
    text = re.sub(r"\n{3,}", "\n\n", text)  # at most one blank line
    return text.strip()


def to_markdown(article: dict) -> str:
    """Full Markdown document for one article.

    The "Article URL:" line is placed at the top and repeated at the bottom so
    the first and last chunks both carry a URL the bot can cite.
    """
    title = article["title"].strip()
    url = article["html_url"]
    body = markdownify(
        clean_html(article["body"], title),
        heading_style="ATX",
        bullets="-",
        table_infer_header=True,
    )
    return (
        f"# {title}\n\n"
        f"Article URL: {url}\n\n"
        f"{_tidy(body)}\n\n"
        f"---\n"
        f"Article URL: {url}\n"
    )


if __name__ == "__main__":
    # Manual run: python converter.py [limit] -> writes articles/<slug>.md
    import logging
    import sys
    from pathlib import Path

    from scraper import fetch_articles

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    n = int(sys.argv[1]) if len(sys.argv) > 1 else None
    out_dir = Path("articles")
    out_dir.mkdir(exist_ok=True)
    articles = fetch_articles(limit=n)
    for a in articles:
        (out_dir / f"{slugify(a)}.md").write_text(to_markdown(a), encoding="utf-8")
    print(f"Wrote {len(articles)} files to {out_dir}/")
