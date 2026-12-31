"""Unit tests for converter.py (no network: articles are fake API dicts)."""

from converter import heading_slug, slugify, to_markdown

URL = "https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns"


def make_article(body: str, title: str = "How to Use YouTube", url: str = URL) -> dict:
    """Minimal article dict shaped like the Zendesk Help Center API response."""
    return {"id": 360051014713, "title": title, "html_url": url, "body": body}


def test_slugify_uses_id_and_lowercase_title_from_url():
    assert slugify(make_article("")) == "360051014713-how-to-use-youtube-with-optisigns"


def test_heading_slug_matches_github_anchor_style():
    assert heading_slug("What You'll Need") == "what-youll-need"
    assert heading_slug("Step 1: Pair") == "step-1-pair"


def test_article_url_is_at_top_and_bottom():
    md = to_markdown(make_article("<p>Hello</p>"))
    assert md.startswith(f"# How to Use YouTube\n\nArticle URL: {URL}\n")
    assert md.rstrip().endswith(f"Article URL: {URL}")
    assert md.count(f"Article URL: {URL}") == 2


def test_relative_links_become_absolute():
    md = to_markdown(make_article('<p><a href="/hc/en-us/articles/123">Guide</a></p>'))
    assert "[Guide](https://support.optisigns.com/hc/en-us/articles/123)" in md


def test_ref_tracking_param_is_removed():
    body = '<p><a href="https://support.optisigns.com/hc/en-us/articles/456?ref=related">Related</a></p>'
    md = to_markdown(make_article(body))
    assert "[Related](https://support.optisigns.com/hc/en-us/articles/456)" in md
    assert "ref=" not in md


def test_toc_anchor_points_to_markdown_heading():
    body = (
        '<ul><li><a href="#WhatYoullNeed">What You\'ll Need</a></li></ul>'
        '<p><a name="WhatYoullNeed"></a></p>'
        '<h2 id="h_01ABC">What You\'ll Need</h2><p>An account.</p>'
    )
    md = to_markdown(make_article(body))
    assert "](#what-youll-need)" in md
    assert "## What You'll Need" in md
    assert "name=" not in md  # empty <a name> anchors are dropped


def test_anchor_to_missing_section_keeps_text_only():
    md = to_markdown(make_article('<p><a href="#Missing">Licensing</a></p>'))
    assert "Licensing" in md
    assert "(#Missing)" not in md


def test_code_block_is_preserved():
    body = '<pre><code class="language-auto">pip install x\nrun y\n</code></pre>'
    md = to_markdown(make_article(body))
    assert "```" in md
    assert "pip install x\nrun y" in md


def test_iframe_becomes_absolute_video_link():
    md = to_markdown(make_article('<iframe src="//www.youtube-nocookie.com/embed/abc"></iframe>'))
    assert "Video: https://www.youtube-nocookie.com/embed/abc" in md
    assert "<iframe" not in md


def test_single_column_table_becomes_quote():
    body = (
        "<table><tbody>"
        "<tr><td><p><strong>NOTE</strong></p></td></tr>"
        "<tr><td>Be careful.</td></tr>"
        "</tbody></table>"
    )
    md = to_markdown(make_article(body))
    assert "> **NOTE**" in md
    assert "Be careful." in md
    assert "|" not in md


def test_data_table_stays_a_markdown_table():
    body = (
        "<table><tbody>"
        "<tr><td>Device</td><td>Path</td></tr>"
        "<tr><td>USB</td><td>/media/usb</td></tr>"
        "</tbody></table>"
    )
    md = to_markdown(make_article(body))
    assert "| --- | --- |" in md
    assert "| USB | /media/usb |" in md


def test_styling_markup_and_extra_blank_lines_are_removed():
    body = (
        '<h3 id="h_x"><span style="color: #434343;">Intro</span></h3>'
        "<p>A</p><p>&nbsp;</p><p>&nbsp;</p><p>B</p>"
    )
    md = to_markdown(make_article(body))
    assert "### Intro" in md
    assert "style" not in md and "<span" not in md
    assert "\xa0" not in md
    assert "\n\n\n" not in md
