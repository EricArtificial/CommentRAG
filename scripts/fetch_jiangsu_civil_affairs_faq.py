from __future__ import annotations

import argparse
import csv
import hashlib
import html
import re
import ssl
import time
import urllib.parse
import urllib.request
from pathlib import Path


BASE_URL = "http://mzt.jiangsu.gov.cn"
LIST_URL = f"{BASE_URL}/col/col78589/index.html"

FIELDNAMES = [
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

LINK_RE = re.compile(r"<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", re.I | re.S)
META_RE = re.compile(r'<meta\s+name=["\']([^"\']+)["\']\s+content=["\']([^"\']*)["\']', re.I)
CONTENT_RE = re.compile(
    r'<meta\s+name=["\']ContentStart["\'][^>]*>(.*?)(?:<!--ZJEG_RSS\.content\.end-->|<meta\s+name=["\']ContentEnd["\'])',
    re.I | re.S,
)
PARA_RE = re.compile(r"<p\b[^>]*>(.*?)</p>", re.I | re.S)
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")
QUESTION_PREFIX_RE = re.compile(r"^(?:[一二三四五六七八九十]+[、.]|\d+[、.．])\s*(.+)")
ELDERCARE_RE = re.compile(
    r"养老|老人|老年|高龄|适老|长护|护工|助餐|赡养|退休|养老金|失能|独居|敬老|养老院|护理|照护|老龄|残疾人|特困|低保|救助"
)
OFF_TOPIC_RE = re.compile(r"婚姻|离婚|收养|社会组织|地名|慈善|退役|军人|基金会|社会团体")


def compact_text(value: object) -> str:
    text = "" if value is None else str(value)
    text = html.unescape(TAG_RE.sub("", text))
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    return SPACE_RE.sub(" ", text).strip()


def stable_hash(value: str, length: int = 12) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


def fetch_text(url: str, context: ssl.SSLContext) -> str:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 FinalMarketEldercareDataset/0.1"},
    )
    with urllib.request.urlopen(request, timeout=30, context=context) as response:
        raw = response.read()
        content_type = response.headers.get("content-type", "")
    encoding = "utf-8"
    charset = re.search(r"charset=([\w-]+)", content_type, re.I)
    if charset:
        encoding = charset.group(1)
    return raw.decode(encoding, "ignore")


def list_detail_urls(list_url: str, context: ssl.SSLContext) -> list[tuple[str, str]]:
    html_text = fetch_text(list_url, context)
    urls: list[tuple[str, str]] = []
    seen: set[str] = set()
    for href, label_html in LINK_RE.findall(html_text):
        url = urllib.parse.urljoin(list_url, href)
        label = compact_text(label_html)
        if "/art/" not in url or "/art_78589_" not in url or not url.endswith(".html"):
            continue
        if not ELDERCARE_RE.search(label):
            continue
        if url in seen:
            continue
        seen.add(url)
        urls.append((url, label))
    return urls


def content_paragraphs(html_text: str) -> list[str]:
    content_match = CONTENT_RE.search(html_text)
    content_html = content_match.group(1) if content_match else html_text
    paragraphs = [compact_text(match) for match in PARA_RE.findall(content_html)]
    paragraphs = [p for p in paragraphs if p and not p.startswith("浏览次数")]
    if paragraphs:
        return paragraphs
    body = compact_text(content_html)
    return [body] if body else []


def question_answer_pairs(paragraphs: list[str], title: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    current_question = ""
    current_answer: list[str] = []
    intro: list[str] = []
    for paragraph in paragraphs:
        question_match = QUESTION_PREFIX_RE.match(paragraph)
        is_question = bool(question_match) and (
            "？" in paragraph or "?" in paragraph or paragraph.endswith("吗") or paragraph.endswith("哪些")
        )
        if is_question:
            if current_question and current_answer:
                pairs.append((current_question, " ".join(current_answer)))
            current_question = compact_text(question_match.group(1))
            current_answer = []
            continue
        if paragraph.startswith(("答：", "答:", "答复：", "答复:")):
            current_answer.append(re.sub(r"^答(?:复)?[:：]\s*", "", paragraph).strip())
        elif current_question:
            current_answer.append(paragraph)
        else:
            intro.append(paragraph)

    if current_question and current_answer:
        pairs.append((current_question, " ".join(current_answer)))
    if not pairs and paragraphs:
        pairs.append((title, " ".join(paragraphs)))
    elif intro and pairs:
        first_question, first_answer = pairs[0]
        pairs[0] = (first_question, f"{' '.join(intro)} {first_answer}".strip())
    return pairs


def parse_detail(url: str, context: ssl.SSLContext) -> list[dict[str, str]]:
    html_text = fetch_text(url, context)
    meta = {compact_text(k): compact_text(v) for k, v in META_RE.findall(html_text)}
    title = meta.get("ArticleTitle", "")
    date = (meta.get("PubDate") or "")[:10]
    topic = meta.get("ColumnName") or "江苏民政常见问题"
    source = meta.get("ContentSource") or "江苏省民政厅"
    pairs = question_answer_pairs(content_paragraphs(html_text), title)

    rows: list[dict[str, str]] = []
    for index, (question, answer) in enumerate(pairs, start=1):
        haystack = f"{title} {question} {answer}"
        if not question or not answer or not ELDERCARE_RE.search(haystack):
            continue
        if OFF_TOPIC_RE.search(haystack) and not re.search(r"养老|老人|老年|高龄|护理|失能|残疾人|低保|特困|救助", haystack):
            continue
        rows.append(
            {
                "item_id": stable_hash(f"{url}::{index}::{question}"),
                "source": "jiangsu_civil_affairs_faq",
                "source_type": "public_faq",
                "date": date,
                "author_or_group": "",
                "topic": title or topic,
                "text": f"问题：{question} 答复：{answer}",
                "rating": "",
                "title": question,
                "url": url,
                "country": "cn",
                "app_id": "",
                "app_name": "",
                "keyword": first_keyword(haystack),
                "forum_name": "江苏省民政厅常见问题",
                "type_name": topic,
                "domain_name": source,
                "state_info": "published",
                "region": "江苏省",
            }
        )
    return rows


def first_keyword(text: str) -> str:
    match = ELDERCARE_RE.search(text)
    return match.group(0) if match else ""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch Jiangsu civil-affairs public FAQ eldercare records.")
    parser.add_argument("--list-url", default=LIST_URL)
    parser.add_argument("--output", type=Path, default=Path("data/raw/jiangsu_civil_affairs_faq.csv"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    context = ssl._create_unverified_context()
    rows: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for detail_url, _label in list_detail_urls(args.list_url, context):
        for row in parse_detail(detail_url, context):
            if row["item_id"] in seen_ids:
                continue
            seen_ids.add(row["item_id"])
            rows.append(row)
        time.sleep(0.25)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    print(f"wrote={args.output}")
    print(f"rows={len(rows)}")


if __name__ == "__main__":
    main()
