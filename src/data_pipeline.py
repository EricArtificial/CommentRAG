from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

import pandas as pd


@dataclass(frozen=True)
class NeedRecord:
    record_id: int
    item_id: str
    source: str
    source_type: str
    date: str
    author_or_group: str
    topic: str
    text: str
    clean_text: str


def clean_comment_text(text: object) -> str:
    raw = "" if pd.isna(text) else str(text)
    raw = raw.replace("\u3000", " ")
    raw = re.sub(r"https?://\S+", " ", raw)
    raw = re.sub(r"\s+", " ", raw)
    return raw.strip()


def _first_present(row: pd.Series, columns: list[str]) -> str:
    for column in columns:
        if column in row and not pd.isna(row[column]):
            value = str(row[column]).strip()
            if value:
                return value
    return ""


def load_comments(csv_path: Path) -> list[NeedRecord]:
    df = pd.read_csv(csv_path)
    df = df.fillna("")
    records: list[NeedRecord] = []

    for idx, row in df.iterrows():
        text = _first_present(
            row,
            [
                "text",
                "comment",
                "content",
                "response",
                "transcript",
                "需求文本",
                "评论",
                "内容",
            ],
        )
        clean_text = clean_comment_text(text)
        if len(clean_text) < 3:
            continue

        records.append(
            NeedRecord(
                record_id=len(records),
                item_id=_first_present(row, ["id", "item_id", "record_id", "comment_id"]) or str(idx),
                source=_first_present(row, ["source", "platform", "channel", "来源", "平台"]),
                source_type=_first_present(row, ["source_type", "type", "data_type", "来源类型"]),
                date=_first_present(row, ["date", "created_at", "published_at", "时间", "日期"]),
                author_or_group=_first_present(row, ["author", "group", "participant", "人群", "用户"]),
                topic=_first_present(row, ["topic", "label", "category", "主题", "标签"]),
                text=text.strip(),
                clean_text=clean_text,
            )
        )

    return records


def source_fingerprint(csv_path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(csv_path.read_bytes())
    return digest.hexdigest()


def write_metadata(records: Iterable[NeedRecord], metadata_path: Path) -> None:
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    with metadata_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")


def read_metadata(metadata_path: Path) -> list[NeedRecord]:
    records: list[NeedRecord] = []
    with metadata_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            item = json.loads(line)
            records.append(NeedRecord(**item))
    return records
