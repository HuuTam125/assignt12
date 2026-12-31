"""Unit tests for the offline helpers in uploader.py (no API calls)."""

from uploader import estimate_chunks


def test_short_text_is_one_chunk():
    assert estimate_chunks("x" * 40) == 1


def test_long_text_uses_sliding_window():
    # 4000 chars ~ 1000 tokens; window step = 400 - 60 = 340 -> ceil(940 / 340) = 3
    assert estimate_chunks("x" * 4000) == 3
