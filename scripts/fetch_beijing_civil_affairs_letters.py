from __future__ import annotations

import argparse
import csv
import html
import re
import ssl
import time
import urllib.parse
import urllib.request
from pathlib import Path


BASE_URL = "https://mzj.beijing.gov.cn/hudong/xinxiang/mzj/sindex"
LIST_URL = f"{BASE_URL}/bjah-index-dept!letterList.action"
DETAIL_URL = f"{BASE_URL}/bjah-index-dept!detail.action"
REFERER = f"{BASE_URL}/xx-mzj.html"

DEFAULT_KEYWORDS = [
    "养老",
    "老年",
    "高龄",
    "失能",
    "老人",
    "补贴",
    "养老助残卡",
    "老龄",
    "残疾人护理",
    "适老",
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

ITEM_RE = re.compile(
    r"\{originalId:'([^']*)',\s*letterType:'([^']*)',\s*letterTypeName:'([^']*)',\s*letterTitle:'([^']*)',\s*showLetterTitle:'([^']*)',\s*createDate:'([^']*)',\s*finishDateReal:'([^']*)'\}"
)
PAGE_RE = re.compile(r"totalPages:'(\d+)'")
META_RE = re.compile(r'<meta\s+name=["\']([^"\']+)["\']\s+content=["\']([^"\']*)["\']', re.I)
TEXT_BLOCK_RE = re.compile(r'<div\s+class=["\'][^"\']*sino-text-cont\s+sino-text-format[^"\']*["\'][^>]*>(.*?)</div>', re.I | re.S)
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")
ELDERCARE_RE = re.compile(
    r"养老|老人|老年|高龄|适老|长护|护工|助餐|赡养|退休|养老金|失能|独居|敬老|养老院|护理|照护|老龄|残疾人"
)


def compact_text(value: object) -> str:
    text = "" if value is None else str(value)
    text = html.unescape(TAG_RE.sub("", text))
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    return SPACE_RE.sub(" ", text).strip()


def fetch_text(url: str, context: ssl.SSLContext) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 FinalMarketEldercareDataset/0.1",
            "Referer": REFERER,
        },
    )
    with urllib.request.urlopen(request, timeout=30, context=context) as response:
        return response.read().decode("utf-8", "ignore")


def search_keyword(keyword: str, pages: int, page_size: int, context: ssl.SSLContext) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    total_pages = pages
    for page in range(1, pages + 1):
        url = LIST_URL + "?" + urllib.parse.urlencode(
            {
                "keyword": keyword,
                "page.pageNo": str(page),
                "page.pageSize": str(page_size),
            }
        )
        text = fetch_text(url, context)
        page_match = PAGE_RE.search(text)
        if page_match:
            total_pages = min(pages, int(page_match.group(1)))
        for match in ITEM_RE.findall(text):
            original_id, _letter_type, type_name, title, show_title, create_date, finish_date = match
            found.append(
                {
                    "original_id": original_id,
                    "type_name": type_name,
                    "title": title or show_title,
                    "date": create_date,
                    "finish_date": finish_date,
                    "keyword": keyword,
                }
            )
        if page >= total_pages:
            break
        time.sleep(0.25)
    return found


def detail_to_row(item: dict[str, str], context: ssl.SSLContext) -> dict[str, str] | None:
    original_id = item["original_id"]
    url = DETAIL_URL + "?" + urllib.parse.urlencode({"originalId": original_id})
    html_text = fetch_text(url, context)
    meta = {compact_text(k): compact_text(v) for k, v in META_RE.findall(html_text)}
    blocks = [compact_text(block) for block in TEXT_BLOCK_RE.findall(html_text)]
    if len(blocks) < 2:
        return None
    question, answer = blocks[0], blocks[1]
    title = meta.get("ArticleTitle") or item["title"]
    haystack = f"{title} {question} {answer}"
    if not ELDERCARE_RE.search(haystack):
        return None
    return {
        "item_id": original_id,
        "source": "beijing_civil_affairs_letters",
        "source_type": "public_interaction",
        "date": meta.get("PubDate") or item["date"],
        "author_or_group": "",
        "topic": title,
        "text": f"问题：{question} 答复：{answer}",
        "rating": "",
        "title": title,
        "url": url,
        "country": "cn",
        "app_id": "",
        "app_name": "",
        "keyword": item["keyword"],
        "forum_name": "北京市民政局政务咨询",
        "type_name": item["type_name"],
        "domain_name": "北京市民政局",
        "state_info": "published",
        "region": "北京市",
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch Beijing civil-affairs public consultation letters.")
    parser.add_argument("--keyword", action="append", help="Search keyword. May be repeated.")
    parser.add_argument("--pages", type=int, default=5)
    parser.add_argument("--page-size", type=int, default=20)
    parser.add_argument("--output", type=Path, default=Path("data/raw/beijing_civil_affairs_letters.csv"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    keywords = args.keyword or DEFAULT_KEYWORDS
    context = ssl._create_unverified_context()
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    for keyword in keywords:
        for item in search_keyword(keyword, pages=args.pages, page_size=args.page_size, context=context):
            original_id = item["original_id"]
            if not original_id or original_id in seen:
                continue
            seen.add(original_id)
            row = detail_to_row(item, context)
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
