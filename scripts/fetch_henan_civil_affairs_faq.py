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


BASE_URL = "https://mzt.henan.gov.cn"
LIST_URL = f"{BASE_URL}/ggfw/ywwd/"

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

LINK_RE = re.compile(r'<li>\s*<span\s+class=["\']date["\']>([^<]+)</span>\s*<a\s+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>\s*</li>', re.I | re.S)
META_RE = re.compile(r'<meta\s+name=["\']([^"\']+)["\']\s+content=["\']([^"\']*)["\']', re.I)
MAIN_RE = re.compile(r'<div\s+class=["\']conBox["\']\s+id=["\']mainCon["\'][^>]*>(.*?)</div>\s*</div>\s*</div>', re.I | re.S)
OPERATOR_RE = re.compile(r'<span\s+class=["\']operator["\'].*?</span>', re.I | re.S)
SCRIPT_RE = re.compile(r"<script\b.*?</script>", re.I | re.S)
STYLE_RE = re.compile(r"<style\b.*?</style>", re.I | re.S)
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")
PAGECOUNT_RE = re.compile(r'id=["\']pageDec["\'][^>]*pagecount=["\'](\d+)["\']', re.I)
PAGESIZE_RE = re.compile(r'id=["\']pageDec["\'][^>]*pagesize=["\'](\d+)["\']', re.I)
ELDERCARE_RE = re.compile(
    r"养老|老人|老年|高龄|适老|长护|护工|助餐|赡养|退休|养老金|失能|独居|敬老|养老院|护理|照护|老龄|残疾|低保|特困|救助|困难家庭|供养"
)
TITLE_KEEP_RE = re.compile(r"养老|老人|老年|高龄|失能|护理|照护|残疾|低保|特困|救助|困难|供养")
OFF_TOPIC_RE = re.compile(r"收养|婚姻|离婚|社会组织|村委|换届|退伍|退役|医保|公墓|地名|基金会|社会团体|福利机构设置|电话表|热线表")


def compact_text(value: object) -> str:
    text = "" if value is None else str(value)
    text = html.unescape(text)
    text = SCRIPT_RE.sub(" ", text)
    text = STYLE_RE.sub(" ", text)
    text = TAG_RE.sub(" ", text)
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    return SPACE_RE.sub(" ", text).strip()


def stable_hash(value: str, length: int = 12) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


def fetch_text(url: str, context: ssl.SSLContext, timeout: float) -> str:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 FinalMarketEldercareDataset/0.1"},
    )
    with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
        raw = response.read()
        content_type = response.headers.get("content-type", "")
    encoding = "utf-8"
    charset = re.search(r"charset=([\w-]+)", content_type, re.I)
    if charset:
        encoding = charset.group(1)
    return raw.decode(encoding, "ignore")


def paged_urls(first_html: str) -> list[str]:
    count_match = PAGECOUNT_RE.search(first_html)
    if not count_match:
        return [LIST_URL]
    size_match = PAGESIZE_RE.search(first_html)
    page_count = int(count_match.group(1))
    page_size = int(size_match.group(1)) if size_match else 10
    pages = max(1, (page_count + page_size - 1) // page_size)
    urls = [LIST_URL]
    urls.extend(f"{LIST_URL}index_{page}.html" for page in range(1, pages))
    return urls


def list_detail_urls(list_url: str, html_text: str) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for date, href, label_html in LINK_RE.findall(html_text):
        title = compact_text(label_html)
        detail_url = urllib.parse.urljoin(list_url, href)
        if not TITLE_KEEP_RE.search(title) or OFF_TOPIC_RE.search(title):
            continue
        if detail_url in seen:
            continue
        seen.add(detail_url)
        rows.append((detail_url, compact_text(date), title))
    return rows


def clean_title(title: str) -> str:
    title = re.sub(r"【[^】]*政策问答第\d+期】", "", title)
    title = title.replace("河南民政", "")
    return compact_text(title.strip(" -_"))


def parse_detail(url: str, fallback_date: str, fallback_title: str, context: ssl.SSLContext, timeout: float) -> dict[str, str] | None:
    html_text = fetch_text(url, context, timeout)
    meta = {compact_text(k): compact_text(v) for k, v in META_RE.findall(html_text)}
    # Some Henan detail pages have stale ArticleTitle metadata, while the list title is correct.
    title = clean_title(fallback_title or meta.get("ArticleTitle", ""))
    date = (meta.get("PubDate") or fallback_date)[:10]
    source = meta.get("ContentSource") or "河南省民政厅"
    column = meta.get("ColumnName") or "业务问答"
    main_match = MAIN_RE.search(html_text)
    main_html = main_match.group(1) if main_match else html_text
    main_html = OPERATOR_RE.sub(" ", main_html)
    answer = compact_text(main_html)
    answer = re.sub(r"^" + re.escape(title) + r"\s*", "", answer)
    answer = re.sub(r"^答[:：]\s*", "", answer)
    haystack = f"{title} {answer} {column}"
    if not title or not answer or not ELDERCARE_RE.search(haystack):
        return None
    if re.search(r"福利机构设置|社会福利机构", haystack):
        return None
    if OFF_TOPIC_RE.search(haystack) and not re.search(r"养老|老人|老年|高龄|护理|失能|残疾|低保|特困|救助|供养", haystack):
        return None
    return {
        "item_id": stable_hash(f"{url}::{title}"),
        "source": "henan_civil_affairs_faq",
        "source_type": "public_faq",
        "date": date,
        "author_or_group": "",
        "topic": title,
        "text": f"问题：{title} 答复：{answer}",
        "rating": "",
        "title": title,
        "url": url,
        "country": "cn",
        "app_id": "",
        "app_name": "",
        "keyword": first_keyword(haystack),
        "forum_name": "河南省民政厅业务问答",
        "type_name": column,
        "domain_name": source,
        "state_info": "published",
        "region": "河南省",
    }


def first_keyword(text: str) -> str:
    match = ELDERCARE_RE.search(text)
    return match.group(0) if match else ""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch Henan civil-affairs public FAQ records.")
    parser.add_argument("--output", type=Path, default=Path("data/raw/henan_civil_affairs_faq.csv"))
    parser.add_argument("--timeout", type=float, default=15.0)
    parser.add_argument("--delay", type=float, default=0.15)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    context = ssl._create_unverified_context()
    first_html = fetch_text(LIST_URL, context, args.timeout)
    rows: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    failures = 0
    for list_url in paged_urls(first_html):
        list_html = first_html if list_url == LIST_URL else fetch_text(list_url, context, args.timeout)
        for detail_url, date, title in list_detail_urls(list_url, list_html):
            try:
                row = parse_detail(detail_url, date, title, context, args.timeout)
            except Exception:
                failures += 1
                row = None
            if row and row["item_id"] not in seen_ids:
                seen_ids.add(row["item_id"])
                rows.append(row)
            time.sleep(args.delay)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    print(f"wrote={args.output}")
    print(f"rows={len(rows)}")
    print(f"failures={failures}")


if __name__ == "__main__":
    main()
