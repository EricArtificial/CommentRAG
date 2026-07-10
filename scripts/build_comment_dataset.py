from __future__ import annotations

import argparse
import csv
import hashlib
import re
from pathlib import Path

import pandas as pd


TARGET_COLUMNS = [
    "item_id",
    "source",
    "source_type",
    "date",
    "author_or_group",
    "topic",
    "text",
    "rating",
    "title",
    "url",
    "country",
    "app_id",
    "app_name",
    "keyword",
    "forum_name",
    "type_name",
    "domain_name",
    "state_info",
    "region",
]

TEXT_COLUMNS = ["text", "comment", "content", "response", "transcript", "需求文本", "评论", "内容"]
PHONE_RE = re.compile(r"(?<!\d)(?:\+?86[- ]?)?1[3-9]\d{9}(?!\d)")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
ID_CARD_RE = re.compile(r"(?<!\d)\d{6}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)")
LONG_NUMBER_RE = re.compile(r"(?<!\d)\d{9,}(?!\d)")
WHITESPACE_RE = re.compile(r"\s+")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def first_present(row: pd.Series, columns: list[str]) -> str:
    for column in columns:
        if column in row and not pd.isna(row[column]):
            value = str(row[column]).strip()
            if value:
                return value
    return ""


def clean_text(value: object) -> str:
    text = "" if pd.isna(value) else str(value)
    text = text.replace("\u3000", " ")
    text = PHONE_RE.sub("[PHONE]", text)
    text = EMAIL_RE.sub("[EMAIL]", text)
    text = ID_CARD_RE.sub("[ID]", text)
    text = LONG_NUMBER_RE.sub("[NUMBER]", text)
    return WHITESPACE_RE.sub(" ", text).strip()


def stable_hash(value: str, length: int = 12) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


def anonymize_author(source: str, author: str) -> str:
    if not author:
        return ""
    return f"{source}_user_{stable_hash(author)}"


def normalize_frame(df: pd.DataFrame, source_hint: str, min_chars: int) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for idx, row in df.fillna("").iterrows():
        source = first_present(row, ["source", "platform", "channel", "来源", "平台"]) or source_hint
        text = clean_text(first_present(row, TEXT_COLUMNS))
        if len(text) < min_chars:
            continue

        item_id = first_present(row, ["item_id", "id", "record_id", "comment_id"])
        if not item_id:
            item_id = f"{source_hint}-{idx}-{stable_hash(text)}"

        author = first_present(row, ["author_or_group", "author", "group", "participant", "人群", "用户"])
        rows.append(
            {
                "item_id": item_id,
                "source": source,
                "source_type": first_present(row, ["source_type", "type", "data_type", "来源类型"]) or "comment",
                "date": first_present(row, ["date", "created_at", "published_at", "时间", "日期"]),
                "author_or_group": anonymize_author(source, author),
                "topic": first_present(row, ["topic", "label", "category", "主题", "标签", "app_name"]),
                "text": text,
                "rating": first_present(row, ["rating", "score", "stars", "评分"]),
                "title": clean_text(first_present(row, ["title", "标题"])),
                "url": first_present(row, ["url", "link", "permalink", "source_url", "链接"]),
                "country": first_present(row, ["country", "region", "国家", "地区"]),
                "app_id": first_present(row, ["app_id", "track_id", "package_name"]),
                "app_name": first_present(row, ["app_name", "track_name"]),
                "keyword": first_present(row, ["keyword", "search_keyword", "关键词"]),
                "forum_name": first_present(row, ["forum_name", "forum", "board", "留言板块"]),
                "type_name": first_present(row, ["type_name", "message_type", "留言类型"]),
                "domain_name": first_present(row, ["domain_name", "domain", "领域"]),
                "state_info": first_present(row, ["state_info", "status", "办理状态"]),
                "region": first_present(row, ["region", "from", "ipPlace", "地区"]),
            }
        )
    return rows


def keep_chinese_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return [row for row in rows if CJK_RE.search(row.get("text", ""))]


def read_source(path: Path, min_chars: int) -> list[dict[str, str]]:
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    return normalize_frame(df, source_hint=path.stem, min_chars=min_chars)


def dedupe(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    seen_ids: set[str] = set()
    seen_texts: set[str] = set()
    unique_rows: list[dict[str, str]] = []
    for row in rows:
        source_key = f"{row['source']}::{row['item_id']}"
        text_key = stable_hash(row["text"].lower())
        if source_key in seen_ids or text_key in seen_texts:
            continue
        seen_ids.add(source_key)
        seen_texts.add(text_key)
        unique_rows.append(row)
    return unique_rows


def write_csv(rows: list[dict[str, str]], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=TARGET_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Normalize raw comments into the eldercare RAG dataset schema.")
    parser.add_argument(
        "--input",
        action="append",
        type=Path,
        default=[],
        help="Raw CSV input. May be repeated. Defaults to data/raw/*.csv.",
    )
    parser.add_argument("--output", type=Path, default=Path("data/eldercare_comments.candidate.csv"))
    parser.add_argument("--min-chars", type=int, default=6)
    parser.add_argument(
        "--chinese-only",
        action="store_true",
        help="Keep only rows whose text contains Chinese characters.",
    )
    args = parser.parse_args()

    input_paths = args.input or sorted(Path("data/raw").glob("*.csv"))
    all_rows: list[dict[str, str]] = []
    for path in input_paths:
        if not path.exists():
            raise FileNotFoundError(path)
        all_rows.extend(read_source(path, min_chars=args.min_chars))

    if args.chinese_only:
        all_rows = keep_chinese_rows(all_rows)

    unique_rows = dedupe(all_rows)
    write_csv(unique_rows, args.output)

    print(f"inputs={len(input_paths)}")
    print(f"raw_rows={len(all_rows)}")
    print(f"deduped_rows={len(unique_rows)}")
    print(f"wrote={args.output}")


if __name__ == "__main__":
    main()
