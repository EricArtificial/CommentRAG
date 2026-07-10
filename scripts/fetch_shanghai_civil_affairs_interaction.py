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


DEFAULT_LIST_URLS = [
    "https://mzj.sh.gov.cn/MZ_zhuzhan2759_0-2-7/index.html",  # 留言公开
    "https://mzj.sh.gov.cn/MZ_zhuzhan874_0-2-7-27/index.html",  # 养老服务
    "https://mzj.sh.gov.cn/MZ_zhuzhan2582_0-2-7-27/index.html",  # 老年综合津贴
    "https://mzj.sh.gov.cn/MZ_zhuzhan873_0-2-7-27/index.html",  # 殡葬服务
    "https://mzj.sh.gov.cn/MZ_zhuzhan2761_0-2-7-27/index.html",  # 残疾人福利
    "https://mzj.sh.gov.cn/MZ_zhuzhan869_0-2-7-27/index.html",  # 社会救助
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

DL_RE = re.compile(r"<dl>(.*?)</dl>", re.I | re.S)
DT_RE = re.compile(r"<dt[^>]*>.*?<span>(.*?)</span>.*?</dt>", re.I | re.S)
DD_RE = re.compile(r"<dd[^>]*>.*?<span>(.*?)</span>.*?</dd>", re.I | re.S)
META_RE = re.compile(r'<meta\s+name=["\']([^"\']+)["\']\s+content=["\']([^"\']*)["\']', re.I)
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")
DATE_RE = re.compile(r"(\d{4})[.\-/年](\d{1,2})[.\-/月](\d{1,2})")
REPLY_DATE_RE = re.compile(r"回复时间：\s*(\d{4})[.\-/年](\d{1,2})[.\-/月](\d{1,2})")
REPLY_UNIT_RE = re.compile(r"回复单位：\s*([^。；;\s]+)")
ELDERCARE_RE = re.compile(
    r"养老|老人|老年|高龄|适老|长护|护工|助餐|赡养|退休|养老金|失能|独居|敬老|养老院|护理|照护|长者|残疾人"
)
OFF_TOPIC_RE = re.compile(r"儿童|婚姻登记|社会组织|地名|慈善")
TOTAL_PAGE_RE = re.compile(r"totalPage:\s*(\d+)")


def compact_text(value: object) -> str:
    text = "" if value is None else str(value)
    text = html.unescape(TAG_RE.sub("", text))
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    return SPACE_RE.sub(" ", text).strip()


def stable_hash(value: str, length: int = 12) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


def iso_date(match: re.Match[str] | None) -> str:
    if not match:
        return ""
    year, month, day = match.groups()
    return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"


def fetch_page(url: str, context: ssl.SSLContext) -> str:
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


def page_topic(meta: dict[str, str]) -> str:
    column = meta.get("ColumnName", "")
    if column and column != "常见问题知识库":
        return column
    return meta.get("ArticleTitle") or "上海民政互动"


def parse_page(url: str, html_text: str) -> list[dict[str, str]]:
    meta = {compact_text(k): compact_text(v) for k, v in META_RE.findall(html_text)}
    topic = page_topic(meta)
    rows: list[dict[str, str]] = []
    for block in DL_RE.findall(html_text):
        title_match = DT_RE.search(block)
        answer_match = DD_RE.search(block)
        if not title_match or not answer_match:
            continue
        raw_title = compact_text(title_match.group(1))
        answer = compact_text(answer_match.group(1))
        date = iso_date(DATE_RE.search(raw_title))
        title = DATE_RE.sub("", raw_title).strip()
        reply_date = iso_date(REPLY_DATE_RE.search(answer))
        reply_unit_match = REPLY_UNIT_RE.search(answer)
        reply_unit = compact_text(reply_unit_match.group(1)) if reply_unit_match else "上海市民政局"
        text = f"问题：{title} 答复：{answer}"
        haystack = f"{topic} {title} {answer}"
        if not ELDERCARE_RE.search(haystack):
            continue
        if OFF_TOPIC_RE.search(haystack) and not re.search(r"养老|老人|老年|高龄|护理|照护|残疾人", haystack):
            continue
        rows.append(
            {
                "item_id": stable_hash(f"{url}::{title}::{answer}"),
                "source": "shanghai_civil_affairs_interaction",
                "source_type": "public_interaction",
                "date": date or reply_date,
                "author_or_group": "",
                "topic": topic,
                "text": text,
                "rating": "",
                "title": title,
                "url": url,
                "country": "cn",
                "app_id": "",
                "app_name": "",
                "keyword": first_keyword(haystack),
                "forum_name": "上海市民政局网上互动",
                "type_name": topic,
                "domain_name": reply_unit,
                "state_info": "published",
                "region": "上海市",
            }
        )
    return rows


def paged_urls(list_url: str, html_text: str) -> list[str]:
    match = TOTAL_PAGE_RE.search(html_text)
    if not match:
        return [list_url]
    total_pages = int(match.group(1))
    urls = [list_url]
    base = list_url.rsplit("/", 1)[0]
    urls.extend(f"{base}/index_{page}.html" for page in range(2, total_pages + 1))
    return urls


def first_keyword(text: str) -> str:
    match = ELDERCARE_RE.search(text)
    return match.group(0) if match else ""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch Shanghai civil-affairs public interaction and FAQ records.")
    parser.add_argument("--list-url", action="append", help="List page URL. May be repeated.")
    parser.add_argument("--output", type=Path, default=Path("data/raw/shanghai_civil_affairs_interaction.csv"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    list_urls = args.list_url or DEFAULT_LIST_URLS
    context = ssl._create_unverified_context()
    rows: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for url in list_urls:
        first_html = fetch_page(url, context)
        for page_url in paged_urls(url, first_html):
            page_html = first_html if page_url == url else fetch_page(page_url, context)
            for row in parse_page(page_url, page_html):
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
