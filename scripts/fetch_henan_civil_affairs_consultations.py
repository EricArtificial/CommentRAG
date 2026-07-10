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


LIST_URL = "https://mzt.henan.gov.cn/hdjl/wszx/list/"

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
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")
SCRIPT_RE = re.compile(r"<script\b.*?</script>", re.I | re.S)
STYLE_RE = re.compile(r"<style\b.*?</style>", re.I | re.S)
ELDERCARE_RE = re.compile(
    r"养老|老人|老年|高龄|适老|长护|护工|助餐|赡养|退休|养老金|失能|独居|敬老|养老院|护理|照护|老龄|残疾|低保|特困|救助|困难家庭"
)
OFF_TOPIC_RE = re.compile(r"收养|婚姻|离婚|社工证|社会工作者|社会组织|村委|换届|安置卡|退伍|退役|医保|公墓|地名|基金会")


def compact_text(value: object) -> str:
    text = "" if value is None else str(value)
    text = html.unescape(TAG_RE.sub("", text))
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    return SPACE_RE.sub(" ", text).strip()


def plain_text(html_text: str) -> str:
    html_text = SCRIPT_RE.sub(" ", html_text)
    html_text = STYLE_RE.sub(" ", html_text)
    return compact_text(html_text)


def stable_hash(value: str, length: int = 12) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


def fetch_text(url: str, context: ssl.SSLContext, timeout: float = 15.0) -> str:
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


def list_detail_urls(
    list_url: str,
    context: ssl.SSLContext,
    *,
    include_all_labels: bool = False,
) -> list[tuple[str, str]]:
    html_text = fetch_text(list_url, context)
    urls: list[tuple[str, str]] = []
    seen: set[str] = set()
    for href, label_html in LINK_RE.findall(html_text):
        url = urllib.parse.urljoin(list_url, href)
        label = compact_text(label_html)
        if "wenda.henan.gov.cn/api/view/preview/pc/" not in url:
            continue
        if not include_all_labels and (not ELDERCARE_RE.search(label) or OFF_TOPIC_RE.search(label)):
            continue
        if url in seen:
            continue
        seen.add(url)
        urls.append((url, label))
    return urls


def extract_between(text: str, start: str, end: str) -> str:
    pattern = re.compile(re.escape(start) + r"\s*(.*?)\s*" + re.escape(end), re.S)
    match = pattern.search(text)
    return compact_text(match.group(1)) if match else ""


def extract_after(text: str, start: str, stop_pattern: str) -> str:
    pattern = re.compile(re.escape(start) + r"\s*(.*?)(?=" + stop_pattern + r"|$)", re.S)
    match = pattern.search(text)
    return compact_text(match.group(1)) if match else ""


def parse_detail(url: str, context: ssl.SSLContext, timeout: float) -> dict[str, str] | None:
    text = plain_text(fetch_text(url, context, timeout=timeout))
    title = extract_between(text, "咨询标题", "提交时间")
    submit_date = extract_between(text, "提交时间", "咨询内容")[:10]
    question = extract_between(text, "咨询内容", "受理回复")
    reply_unit = extract_between(text, "回复单位", "回复时间") or "河南省民政厅"
    reply_date = extract_between(text, "回复时间", "回复内容")[:10]
    answer = extract_after(text, "回复内容", r"(?:请您对回复内容评价|网上咨询_河南省人民政府门户网站)")

    haystack = f"{title} {question} {answer}"
    if not title or not question or not answer or not ELDERCARE_RE.search(haystack):
        return None
    if OFF_TOPIC_RE.search(haystack) and not re.search(r"养老|老人|老年|高龄|护理|失能|残疾|低保|特困|救助|困难家庭", haystack):
        return None

    return {
        "item_id": stable_hash(f"{url}::{title}::{question}"),
        "source": "henan_civil_affairs_consultations",
        "source_type": "public_consultation",
        "date": reply_date or submit_date,
        "author_or_group": "",
        "topic": title,
        "text": f"咨询内容：{question} 答复：{answer}",
        "rating": "",
        "title": title,
        "url": url,
        "country": "cn",
        "app_id": "",
        "app_name": "",
        "keyword": first_keyword(haystack),
        "forum_name": "河南省民政厅咨询选登",
        "type_name": "咨询选登",
        "domain_name": reply_unit,
        "state_info": "published",
        "region": "河南省",
    }


def first_keyword(text: str) -> str:
    match = ELDERCARE_RE.search(text)
    return match.group(0) if match else ""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch Henan civil-affairs public consultation records.")
    parser.add_argument("--list-url", default=LIST_URL)
    parser.add_argument("--include-all-labels", action="store_true")
    parser.add_argument("--max-items", type=int, default=0, help="Maximum detail links to inspect; 0 means all.")
    parser.add_argument("--timeout", type=float, default=15.0)
    parser.add_argument("--delay", type=float, default=0.15)
    parser.add_argument("--output", type=Path, default=Path("data/raw/henan_civil_affairs_consultations.csv"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    context = ssl._create_unverified_context()
    detail_urls = list_detail_urls(args.list_url, context, include_all_labels=args.include_all_labels)
    if args.max_items > 0:
        detail_urls = detail_urls[: args.max_items]

    rows: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    failures = 0
    for detail_url, _label in detail_urls:
        try:
            row = parse_detail(detail_url, context, timeout=args.timeout)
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
    print(f"inspected={len(detail_urls)}")
    print(f"failures={failures}")


if __name__ == "__main__":
    main()
