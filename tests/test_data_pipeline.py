from pathlib import Path

from src.data_pipeline import clean_comment_text, load_comments, source_fingerprint
from scripts.build_comment_dataset import read_source


def test_clean_comment_text_normalizes_whitespace_and_urls():
    assert clean_comment_text(" hello\nhttps://example.com\tworld ") == "hello world"


def test_load_pilot_dataset_has_required_fields():
    records = load_comments(Path("tests/fixtures/eldercare_comments_sample.csv"))
    assert len(records) > 0
    first = records[0]
    assert first.item_id
    assert first.source
    assert first.clean_text


def test_source_fingerprint_is_stable_sha256():
    fingerprint = source_fingerprint(Path("tests/fixtures/eldercare_comments_sample.csv"))
    assert len(fingerprint) == 64


def test_raw_source_ids_keep_leading_zeroes(tmp_path):
    raw = tmp_path / "raw.csv"
    raw.write_text(
        "item_id,source,text\n"
        "012345,guangzhou_12345,养老咨询内容\n",
        encoding="utf-8",
    )

    rows = read_source(raw, min_chars=1)

    assert rows[0]["item_id"] == "012345"
