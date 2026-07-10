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


BASE_URL = "https://mzt.hunan.gov.cn"
LIST_URL = f"{BASE_URL}/mzt/zxts/cjwt/index.html"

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
BODY_RE = re.compile(r'<div\s+class=["\']main_con_zw["\'][^>]*>(.*?)</div>', re.I | re.S)
PAGE_RE = re.compile(r"createPageHTML\('paging',(\d+),\s*\d+,'index','html',\d+\)")
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")
QA_PAIR_RE = re.compile(
    r"(?:\d+[、.])?【问】(?P<question>.*?)(?:【答复】|【答】)(?P<answer>.*?)(?=(?:\d+[、.])?【问】|$)"
)
CONTENT_REPLY_RE = re.compile(r"\[内容\](?P<question>.*?)\[回复\](?P<answer>.*)")
ELDERCARE_RE = re.compile(
    r"养老|老人|老年|高龄|适老|长护|护工|助餐|赡养|退休|养老金|失能|独居|敬老|养老院|护理|照护|老龄|残疾人"
)
OFF_TOPIC_RE = re.compile(r"婚姻|离婚|收养|儿童")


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


def paged_list_urls(first_html: str) -> list[str]:
    match = PAGE_RE.search(first_html)
    if not match:
        return [LIST_URL]
    total_pages = int(match.group(1))
    urls = [LIST_URL]
    urls.extend(f"{BASE_URL}/mzt/zxts/cjwt/index_{page}.html" for page in range(2, total_pages + 1))
    return urls


def detail_urls(list_url: str, html_text: str) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()
    for href, label_html in LINK_RE.findall(html_text):
        url = urllib.parse.urljoin(list_url, href)
        label = compact_text(label_html)
        if "/mzt/zxts/cjwt/" not in url or not url.endswith(".html"):
            continue
        if not ELDERCARE_RE.search(f"{label} {url}"):
            continue
        if url in seen:
            continue
        seen.add(url)
        urls.append(url)
    return urls


def parse_detail(url: str, html_text: str) -> list[dict[str, str]]:
    meta = {compact_text(k): compact_text(v) for k, v in META_RE.findall(html_text)}
    title = meta.get("ArticleTitle") or ""
    date = (meta.get("PubDate") or "")[:10]
    body_match = BODY_RE.search(html_text)
    body = compact_text(body_match.group(1) if body_match else "")
    if not body:
        return []

    pairs: list[tuple[str, str]] = []
    for match in QA_PAIR_RE.finditer(body):
        pairs.append((compact_text(match.group("question")), compact_text(match.group("answer"))))
    if not pairs:
        content_match = CONTENT_REPLY_RE.search(body)
        if content_match:
            pairs.append((compact_text(content_match.group("question")), compact_text(content_match.group("answer"))))
    if not pairs and ELDERCARE_RE.search(f"{title} {body}"):
        pairs.append((title, body))

    rows: list[dict[str, str]] = []
    for index, (question, answer) in enumerate(pairs, start=1):
        haystack = f"{title} {question} {answer}"
        if not question or not answer or not ELDERCARE_RE.search(haystack):
            continue
        if OFF_TOPIC_RE.search(haystack) and not re.search(r"养老|老人|老年|高龄|适老|护理|失能|残疾人", haystack):
            continue
        rows.append(
            {
                "item_id": stable_hash(f"{url}::{index}::{question}"),
                "source": "hunan_civil_affairs_faq",
                "source_type": "public_faq",
                "date": date,
                "author_or_group": "",
                "topic": title or "湖南民政常见问题",
                "text": f"问题：{question} 答复：{answer}",
                "rating": "",
                "title": question,
                "url": url,
                "country": "cn",
                "app_id": "",
                "app_name": "",
                "keyword": first_keyword(haystack),
                "forum_name": "湖南省民政厅常见问题",
                "type_name": "常见问题",
                "domain_name": "湖南省民政厅",
                "state_info": "published",
                "region": "湖南省",
            }
        )
    return rows


def first_keyword(text: str) -> str:
    match = ELDERCARE_RE.search(text)
    return match.group(0) if match else ""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch Hunan civil-affairs public FAQ records.")
    parser.add_argument("--output", type=Path, default=Path("data/raw/hunan_civil_affairs_faq.csv"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    context = ssl._create_unverified_context()
    first_html = fetch_text(LIST_URL, context)
    rows: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for list_url in paged_list_urls(first_html):
        list_html = first_html if list_url == LIST_URL else fetch_text(list_url, context)
        for detail_url in detail_urls(list_url, list_html):
            for row in parse_detail(detail_url, fetch_text(detail_url, context)):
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
