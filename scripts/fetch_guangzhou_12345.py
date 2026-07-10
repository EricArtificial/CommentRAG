from __future__ import annotations

import argparse
import csv
import html
import json
import re
import ssl
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


BASE_URL = "https://www.gz.gov.cn"
LIST_URL = f"{BASE_URL}/gz12345/orderInterf/listCaseOpen.do"
DETAIL_URL = f"{BASE_URL}/gz12345/orderInterf/caseDetail.do"
REFERER = f"{BASE_URL}/gz12345/orderInterf/main.do"

DEFAULT_KEYWORDS = [
    "养老",
    "养老金",
    "退休",
    "高龄补贴",
    "长护险",
    "老年",
    "居家养老",
    "老年助餐",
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
TD_RE = re.compile(r"<th[^>]*>(.*?)</th>\s*<td[^>]*>(.*?)</td>", re.I | re.S)
META_RE = re.compile(r'<meta\s+name=["\']([^"\']+)["\']\s+content=["\']?([^"\'>]*)', re.I)
ELDERCARE_RE = re.compile(
    r"养老|老人|老年|高龄|适老|长护|助餐|退休|养老金|失能|独居|敬老|养老院|护理"
)


def compact_text(value: object) -> str:
    text = "" if value is None else str(value)
    text = html.unescape(TAG_RE.sub("", text))
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    return SPACE_RE.sub(" ", text).strip()


def post_json(url: str, data: dict[str, str], context: ssl.SSLContext) -> dict[str, Any]:
    body = urllib.parse.urlencode(data).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "User-Agent": "Mozilla/5.0 FinalMarketEldercareDataset/0.1",
            "Referer": REFERER,
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json, text/javascript, */*; q=0.01",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30, context=context) as response:
        return json.loads(response.read().decode("utf-8", "ignore"))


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


def search_cases(keyword: str, pages: int, context: ssl.SSLContext) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for page in range(1, pages + 1):
        payload = post_json(
            LIST_URL,
            {
                "page": str(page),
                "keyWord": keyword,
                "orderType": "",
                "sysOrgId0": "",
                "deptName0": "",
            },
            context,
        )
        cases = payload.get("cases") or []
        if not cases:
            break
        for case in cases:
            case["_keyword"] = keyword
            found.append(case)
        page_info = payload.get("page") or {}
        if int(page_info.get("pageNum") or page) >= int(page_info.get("pageCount") or page):
            break
        time.sleep(0.35)
    return found


def parse_detail(html_text: str) -> dict[str, str]:
    fields = {compact_text(key): compact_text(value) for key, value in TD_RE.findall(html_text)}
    for key, value in META_RE.findall(html_text):
        fields.setdefault(compact_text(key), compact_text(value))
    return fields


def detail_to_row(case: dict[str, Any], fields: dict[str, str]) -> dict[str, str] | None:
    inst_id = compact_text(case.get("instId"))
    title = (
        fields.get("事项主题")
        or fields.get("ArticleTitle")
        or compact_text(case.get("requestTopic"))
    )
    request_text = fields.get("事项内容", "")
    reply_text = fields.get("回复情况", "")
    text_parts = []
    if request_text:
        text_parts.append(request_text)
    if reply_text:
        text_parts.append(f"回复情况：{reply_text}")
    text = " ".join(text_parts)
    haystack = f"{title} {text}"
    if not inst_id or not text or not ELDERCARE_RE.search(haystack):
        return None
    return {
        "item_id": inst_id,
        "source": "guangzhou_12345",
        "source_type": "public_service_case",
        "date": (fields.get("留言时间") or compact_text(case.get("registerDate")))[:10],
        "author_or_group": "",
        "topic": title,
        "text": text,
        "rating": "",
        "title": title,
        "url": f"{DETAIL_URL}?{urllib.parse.urlencode({'instId': inst_id})}",
        "country": "cn",
        "app_id": "",
        "app_name": "",
        "keyword": compact_text(case.get("_keyword")),
        "forum_name": "广州12345政务服务便民热线",
        "type_name": compact_text(case.get("orderType")),
        "domain_name": compact_text(fields.get("回复单位")),
        "state_info": compact_text(case.get("orderStatus") or fields.get("处理状态")),
        "region": "广东省 广州市",
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch public Guangzhou 12345 eldercare cases.")
    parser.add_argument("--keyword", action="append", help="Search keyword. May be repeated.")
    parser.add_argument("--pages", type=int, default=2)
    parser.add_argument("--output", type=Path, default=Path("data/raw/guangzhou_12345.csv"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    keywords = args.keyword or DEFAULT_KEYWORDS
    context = ssl._create_unverified_context()
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    for keyword in keywords:
        for case in search_cases(keyword, pages=args.pages, context=context):
            inst_id = compact_text(case.get("instId"))
            if not inst_id or inst_id in seen:
                continue
            seen.add(inst_id)
            detail_html = fetch_text(f"{DETAIL_URL}?{urllib.parse.urlencode({'instId': inst_id})}", context)
            row = detail_to_row(case, parse_detail(detail_html))
            if row:
                rows.append(row)
            time.sleep(0.35)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    print(f"wrote={args.output}")
    print(f"rows={len(rows)}")


if __name__ == "__main__":
    main()
