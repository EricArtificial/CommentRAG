from __future__ import annotations

import argparse
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.analyze_eldercare_needs import (
    assess_value,
    classify_audience,
    classify_demands,
    classify_sentiment,
    normalize_text,
)


W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
INTERVIEW_HEADING_RE = re.compile(r"^访谈\s*(\d+)$")
SPEAKER_RE = re.compile(r"^说话人\s*(\d+)$")
SUMMARY_MARKER = "【总结】"
TRANSCRIPT_MARKER = "【原文】"
FIELD_SOURCE = "field_interview"


@dataclass(frozen=True)
class Turn:
    speaker: str
    text: str


@dataclass(frozen=True)
class Interview:
    interview_no: int
    summary_lines: list[str]
    turns: list[Turn]


def extract_docx_paragraphs(docx_path: Path) -> list[str]:
    """Extract visible paragraph text from a docx without requiring python-docx."""
    with zipfile.ZipFile(docx_path) as package:
        xml = package.read("word/document.xml")
    root = ElementTree.fromstring(xml)
    paragraphs: list[str] = []
    for paragraph in root.iter(f"{W_NS}p"):
        parts = [node.text or "" for node in paragraph.iter(f"{W_NS}t")]
        text = normalize_text("".join(parts))
        if text:
            paragraphs.append(text)
    return paragraphs


def parse_interviews(paragraphs: list[str]) -> list[Interview]:
    interviews: list[Interview] = []
    current_no: int | None = None
    summary_lines: list[str] = []
    turns: list[Turn] = []
    section = ""
    current_speaker = ""
    current_turn: list[str] = []

    def flush_turn() -> None:
        nonlocal current_turn
        if current_speaker and current_turn:
            text = normalize_text(" ".join(current_turn))
            if text:
                turns.append(Turn(speaker=current_speaker, text=text))
        current_turn = []

    def flush_interview() -> None:
        nonlocal summary_lines, turns, section, current_speaker, current_turn, current_no
        flush_turn()
        if current_no is not None:
            interviews.append(
                Interview(
                    interview_no=current_no,
                    summary_lines=summary_lines,
                    turns=turns,
                )
            )
        summary_lines = []
        turns = []
        section = ""
        current_speaker = ""
        current_turn = []

    for paragraph in paragraphs:
        heading = INTERVIEW_HEADING_RE.match(paragraph)
        if heading:
            flush_interview()
            current_no = int(heading.group(1))
            continue

        if current_no is None:
            continue
        if paragraph == SUMMARY_MARKER:
            flush_turn()
            section = "summary"
            continue
        if paragraph == TRANSCRIPT_MARKER:
            flush_turn()
            section = "transcript"
            continue

        speaker = SPEAKER_RE.match(paragraph)
        if section == "transcript" and speaker:
            flush_turn()
            current_speaker = f"说话人 {speaker.group(1)}"
            continue

        if section == "summary":
            summary_lines.append(paragraph.lstrip("·").strip())
        elif section == "transcript" and current_speaker:
            current_turn.append(paragraph)

    flush_interview()
    return interviews


def infer_interviewer(turns: list[Turn]) -> str:
    question_counts: dict[str, int] = {}
    turn_counts: dict[str, int] = {}
    for turn in turns:
        question_counts[turn.speaker] = question_counts.get(turn.speaker, 0) + turn.text.count("？") + turn.text.count("?")
        turn_counts[turn.speaker] = turn_counts.get(turn.speaker, 0) + 1
    if not question_counts:
        return ""
    return max(question_counts, key=lambda speaker: (question_counts[speaker], turn_counts.get(speaker, 0)))


def make_summary_text(lines: list[str]) -> str:
    cleaned = [line for line in lines if line and line != "总结"]
    return normalize_text("；".join(cleaned))


def topic_from_labels(labels: list[str]) -> str:
    if not labels:
        return "养老访谈"
    priority = [
        "养老机构与社区服务",
        "医疗健康与陪诊",
        "居家照料与生活协助",
        "经济保障与费用负担",
        "适老化改造与居家安全",
        "精神慰藉与社会参与",
        "服务质量与消费保障",
        "家庭照护者支持",
    ]
    for label in priority:
        if label in labels:
            return label
    return labels[0]


def add_interview_label_fallbacks(text: str, labels: list[str]) -> list[str]:
    expanded = list(labels)
    fallbacks = {
        "精神慰藉与社会参与": ["活动空间", "熟人圈子", "闲余时间", "陪伴", "打发"],
        "医疗健康与陪诊": ["大病统筹", "疾病保险", "健康养老", "阿尔茨海默"],
        "经济保障与费用负担": ["大病统筹", "收费", "承担不起", "性价比"],
        "服务质量与消费保障": ["真实案例", "信任", "信用度", "诱导", "虚构", "广告"],
    }
    for label, terms in fallbacks.items():
        if label not in expanded and any(term in text for term in terms):
            expanded.append(label)
    return expanded


def make_record(
    *,
    item_id: str,
    interview_no: int,
    segment_type: str,
    text: str,
    speaker: str,
    question: str,
) -> dict[str, object]:
    clean_text = normalize_text(text)
    labels = add_interview_label_fallbacks(clean_text, classify_demands(clean_text))
    row = pd.Series({"topic": "养老访谈", "source_type": "field_interview"})
    status, reason, score = assess_value(row, clean_text, labels)
    if status == "剔除" and labels:
        status = "补充有效"
        reason = "访谈片段包含可识别养老需求，按访谈资料纳入"
    elif status == "剔除" and len(re.sub(r"[\W_]+", "", clean_text)) >= 18:
        status = "补充有效"
        reason = "访谈片段提供产品认知或营销反馈，按访谈资料纳入"

    return {
        "item_id": item_id,
        "source": FIELD_SOURCE,
        "source_type": "field_interview",
        "date": "",
        "author_or_group": speaker or "访谈受访者",
        "topic": topic_from_labels(labels),
        "text": clean_text,
        "rating": "",
        "title": f"访谈{interview_no}-{segment_type}",
        "url": "",
        "country": "cn",
        "app_id": "",
        "app_name": "",
        "keyword": "",
        "forum_name": "",
        "type_name": segment_type,
        "domain_name": "field_interview",
        "state_info": question,
        "region": "",
        "clean_text": clean_text,
        "analysis_text": clean_text,
        "initial_value_status": status,
        "initial_exclusion_reason": "" if status != "剔除" else reason,
        "value_status": status,
        "selection_reason": reason,
        "exclusion_reason": "" if status != "剔除" else reason,
        "relevance_score": score,
        "audience": classify_audience(clean_text),
        "sentiment": classify_sentiment(clean_text, ""),
        "demand_labels": "|".join(labels),
        "demand_count": len(labels),
    }


def build_interview_records(interviews: list[Interview]) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for interview in interviews:
        summary = make_summary_text(interview.summary_lines)
        if summary:
            records.append(
                make_record(
                    item_id=f"interview_{interview.interview_no:02d}_summary",
                    interview_no=interview.interview_no,
                    segment_type="summary",
                    text=summary,
                    speaker="访谈总结",
                    question="",
                )
            )

        interviewer = infer_interviewer(interview.turns)
        last_question = ""
        answer_index = 0
        for turn in interview.turns:
            if turn.speaker == interviewer:
                if "？" in turn.text or "?" in turn.text:
                    last_question = turn.text
                continue
            text = normalize_text(turn.text)
            compact = re.sub(r"[\W_]+", "", text)
            if len(compact) < 10:
                continue
            answer_index += 1
            combined = text if not last_question else f"问题：{last_question} 回答：{text}"
            records.append(
                make_record(
                    item_id=f"interview_{interview.interview_no:02d}_answer_{answer_index:02d}",
                    interview_no=interview.interview_no,
                    segment_type="answer",
                    text=combined,
                    speaker=turn.speaker,
                    question=last_question,
                )
            )
    return records


def import_interviews(docx_path: Path, segments_path: Path, knowledge_base_path: Path) -> tuple[int, int]:
    paragraphs = extract_docx_paragraphs(docx_path)
    interviews = parse_interviews(paragraphs)
    records = build_interview_records(interviews)
    if not records:
        raise RuntimeError(f"No interview records extracted from {docx_path}")

    segments_path.parent.mkdir(parents=True, exist_ok=True)
    segment_df = pd.DataFrame(records)
    segment_df.to_csv(segments_path, index=False)

    base_df = pd.read_csv(knowledge_base_path, dtype=str, keep_default_na=False)
    base_df = base_df.loc[base_df["source"] != FIELD_SOURCE].copy()
    for column in base_df.columns:
        if column not in segment_df.columns:
            segment_df[column] = ""
    segment_df = segment_df[base_df.columns]
    combined = pd.concat([base_df, segment_df], ignore_index=True)
    combined.to_csv(knowledge_base_path, index=False)
    return len(interviews), len(segment_df)


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean, split, and import field interview docx data.")
    parser.add_argument("--docx", type=Path, default=Path("访谈数据.docx"))
    parser.add_argument("--segments", type=Path, default=Path("data/interviews/interview_segments.csv"))
    parser.add_argument(
        "--knowledge-base",
        type=Path,
        default=Path("data/analysis/eldercare_comments_valid.csv"),
    )
    args = parser.parse_args()

    interview_count, segment_count = import_interviews(
        args.docx,
        args.segments,
        args.knowledge_base,
    )
    print(f"interviews={interview_count}")
    print(f"segments={segment_count}")
    print(f"segments_csv={args.segments}")
    print(f"knowledge_base={args.knowledge_base}")


if __name__ == "__main__":
    main()
