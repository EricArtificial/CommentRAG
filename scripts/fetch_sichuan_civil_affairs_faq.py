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


BASE_URL = "https://mzt.sc.gov.cn"
DEFAULT_LIST_URLS = [
    f"{BASE_URL}/scmzt/elderlyWorkFaq/zmhd_faq_list.shtml",
    f"{BASE_URL}/scmzt/elderlyCareServiceFaq/zmhd_faq_list.shtml",
    f"{BASE_URL}/scmzt/funeralFaq/zmhd_faq_list.shtml",
    f"{BASE_URL}/scmzt/disabilityWelfareFaq/zmhd_faq_list.shtml",
    f"{BASE_URL}/scmzt/socialAssistanceFaq/zmhd_faq_list.shtml",
]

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

TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")
LINK_RE = re.compile(r"<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", re.I | re.S)
META_RE = re.compile(r'<meta\s+name=["\']([^"\']+)["\']\s+content=["\']([^"\']*)["\']', re.I)
QUESTION_RE = re.compile(r'<div\s+class=["\']qus["\'][^>]*>(.*?)</div>', re.I | re.S)
ANSWER_RE = re.compile(r'<div\s+class=["\']hdnr["\'][^>]*>(.*?)</div>', re.I | re.S)
SOURCE_RE = re.compile(r"来源：\s*([^<\s]+)")
DATE_RE = re.compile(r"发布时间：\s*(\d{4}-\d{2}-\d{2})")
ELDERCARE_RE = re.compile(
    r"养老|老人|老年|高龄|适老|长护|护工|助餐|赡养|退休|养老金|失能|独居|敬老|养老院|护理|老龄"
)
OFF_TOPIC_RE = re.compile(r"儿童|婚姻登记|慈善捐赠|社会组织|地名")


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
        return response.read().decode("utf-8", "ignore")


def list_detail_urls(list_url: str, context: ssl.SSLContext) -> list[tuple[str, str]]:
    html_text = fetch_text(list_url, context)
    urls: list[tuple[str, str]] = []
    seen: set[str] = set()
    for href, label_html in LINK_RE.findall(html_text):
        url = urllib.parse.urljoin(list_url, href)
        label = compact_text(label_html)
        if "/2025/" not in url or not url.endswith(".shtml"):
            continue
        if url in seen:
            continue
        seen.add(url)
        urls.append((url, label))
    return urls


def parse_detail(url: str, context: ssl.SSLContext) -> dict[str, str] | None:
    html_text = fetch_text(url, context)
    meta = {compact_text(k): compact_text(v) for k, v in META_RE.findall(html_text)}
    question_match = QUESTION_RE.search(html_text)
    answer_match = ANSWER_RE.search(html_text)
    question = compact_text(question_match.group(1) if question_match else meta.get("ArticleTitle", ""))
    answer = compact_text(answer_match.group(1) if answer_match else "")
    if not question or not answer:
        return None

    haystack = f"{question} {answer} {meta.get('ColumnName', '')}"
    if not ELDERCARE_RE.search(haystack):
        return None
    if OFF_TOPIC_RE.search(haystack) and not re.search(r"老人|老年|养老|高龄|护理|救助", haystack):
        return None

    date_match = DATE_RE.search(html_text)
    source_match = SOURCE_RE.search(html_text)
    column = meta.get("ColumnName", "")
    return {
        "item_id": stable_hash(url),
        "source": "sichuan_civil_affairs_faq",
        "source_type": "public_faq",
        "date": date_match.group(1) if date_match else meta.get("PubDate", "")[:10],
        "author_or_group": "",
        "topic": column or "四川民政 FAQ",
        "text": f"问题：{question} 答复：{answer}",
        "rating": "",
        "title": question,
        "url": url,
        "country": "cn",
        "app_id": "",
        "app_name": "",
        "keyword": first_keyword(haystack),
        "forum_name": "四川省民政厅政民互动常见问题知识库",
        "type_name": column,
        "domain_name": source_match.group(1) if source_match else "四川省民政厅",
        "state_info": "published",
        "region": "四川省",
    }


def first_keyword(text: str) -> str:
    match = ELDERCARE_RE.search(text)
    return match.group(0) if match else ""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch public Sichuan civil-affairs FAQ eldercare records.")
    parser.add_argument("--list-url", action="append", help="FAQ list URL. May be repeated.")
    parser.add_argument("--output", type=Path, default=Path("data/raw/sichuan_civil_affairs_faq.csv"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    context = ssl._create_unverified_context()
    list_urls = args.list_url or DEFAULT_LIST_URLS
    rows: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for list_url in list_urls:
        for detail_url, _label in list_detail_urls(list_url, context):
            if detail_url in seen_urls:
                continue
            seen_urls.add(detail_url)
            row = parse_detail(detail_url, context)
            if row:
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
