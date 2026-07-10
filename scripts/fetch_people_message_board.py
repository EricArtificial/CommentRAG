from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


APP_CODE = "PC42ce3bfa4980a9"
BASE_URL = "https://liuyan.people.com.cn"
DEFAULT_KEYWORDS = [
    "居家养老",
    "养老服务",
    "老年助餐",
    "适老化改造",
    "高龄补贴",
    "长期护理保险",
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
ELDERCARE_RE = re.compile(
    r"养老|老人|老年|高龄|适老|长护|护工|助餐|赡养|退休|养老金|失能|独居|敬老|养老院"
)
OFF_TOPIC_RE = re.compile(
    r"生育|产妇|羊水|育儿|汽车|车辆|车险|车损险|家电|家居家装|粮食补贴|种粮|退保"
)
STRONG_ELDERCARE_RE = re.compile(r"养老|老人|老年|适老|长护|护工|助餐|赡养|养老金|失能|独居|敬老|养老院")


def compact_text(value: object) -> str:
    text = "" if value is None else str(value)
    text = html.unescape(TAG_RE.sub("", text))
    return SPACE_RE.sub(" ", text.replace("\u3000", " ")).strip()


def iso_from_unix(value: object) -> str:
    try:
        timestamp = int(value)
    except (TypeError, ValueError):
        return ""
    return dt.datetime.fromtimestamp(timestamp, tz=dt.timezone.utc).date().isoformat()


def signed_payload(path: str, param: dict[str, Any]) -> bytes:
    base_path = path.split("?", 1)[0]
    param_text = json.dumps(param, ensure_ascii=False, separators=(",", ":"))
    secret = hashlib.md5(APP_CODE.encode("utf-8")).hexdigest()[:16]
    signature = hashlib.md5((base_path + param_text + secret).encode("utf-8")).hexdigest()
    body = {
        "appCode": APP_CODE,
        "token": None,
        "signature": signature,
        "param": param_text,
    }
    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def post_json(path: str, param: dict[str, Any], referer: str) -> dict[str, Any]:
    request = urllib.request.Request(
        BASE_URL + path,
        data=signed_payload(path, param),
        headers={
            "User-Agent": "Mozilla/5.0 FinalMarketEldercareDataset/0.1",
            "Referer": referer,
            "Content-Type": "application/json;charset=UTF-8",
            "Accept": "application/json, text/plain, */*",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8", "ignore"))


def search_keyword(keyword: str, pages: int, rows: int, position: int) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    referer = BASE_URL + "/messageSearch?" + urllib.parse.urlencode({"keywords": keyword})
    for page in range(1, pages + 1):
        param = {
            "position": position,
            "keywords": keyword,
            "fid": None,
            "domainId": None if position == 0 else None,
            "typeId": None if position == 0 else None,
            "timeRange": None,
            "ansChecked": False,
            "stTime": None,
            "sortType": "0",
            "page": page,
            "rows": rows,
        }
        if position == 1:
            param.pop("domainId", None)
            param.pop("typeId", None)
        try:
            payload = post_json("/v2/threads/search?sortType=0", param, referer=referer)
        except (urllib.error.URLError, TimeoutError) as exc:
            print(f"warning: search failed keyword={keyword} page={page} error={exc}")
            break
        if payload.get("code") != 0:
            print(f"warning: search failed keyword={keyword} page={page} msg={payload.get('msg')}")
            break
        items = (payload.get("data") or {}).get("data") or []
        if not items:
            break
        for item in items:
            item["_keyword"] = keyword
            found.append(item)
        time.sleep(0.5)
    return found


def fetch_thread(tid: object) -> dict[str, Any] | None:
    if not tid:
        return None
    referer = f"{BASE_URL}/threads/content?tid={tid}"
    try:
        payload = post_json("/v1/threads/content", {"tid": str(tid)}, referer=referer)
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"warning: content failed tid={tid} error={exc}")
        return None
    if (payload.get("result") or {}).get("code") != "0":
        return None
    content_list = (payload.get("resultData") or {}).get("contentList") or []
    return content_list[0] if content_list else None


def to_row(item: dict[str, Any], full: dict[str, Any] | None) -> dict[str, str]:
    source = full or item
    tid = source.get("objId") or item.get("tid")
    topic = source.get("topic") or item.get("topic") or {}
    text = compact_text(source.get("content") or item.get("content"))
    title = compact_text(source.get("subject") or item.get("subject"))
    region = compact_text(source.get("from") or item.get("from"))
    forum_name = compact_text(source.get("forumName") or item.get("forumName"))
    return {
        "item_id": str(tid),
        "source": "people_leader_message_board",
        "source_type": "public_message",
        "date": iso_from_unix(source.get("createDateline") or item.get("createDateline")),
        "author_or_group": compact_text(source.get("nickName") or item.get("nickName")),
        "topic": compact_text(topic.get("topicName") if isinstance(topic, dict) else topic) or compact_text(item.get("_keyword")),
        "text": text,
        "rating": "",
        "title": title,
        "url": f"{BASE_URL}/threads/content?tid={tid}",
        "country": "cn",
        "app_id": "",
        "app_name": "",
        "keyword": compact_text(item.get("_keyword")),
        "forum_name": forum_name,
        "type_name": compact_text(source.get("typeName") or item.get("typeName")),
        "domain_name": compact_text(source.get("domainName") or item.get("domainName")),
        "state_info": compact_text(source.get("stateInfo") or item.get("stateInfo")),
        "region": region,
    }


def is_eldercare_related(row: dict[str, str]) -> bool:
    title = row.get("title", "")
    haystack = " ".join(
        [
            title,
            row.get("text", ""),
            row.get("forum_name", ""),
        ]
    )
    if not ELDERCARE_RE.search(haystack):
        return False
    if OFF_TOPIC_RE.search(title) and not STRONG_ELDERCARE_RE.search(title):
        return False
    if OFF_TOPIC_RE.search(haystack) and not STRONG_ELDERCARE_RE.search(haystack):
        return False
    return True


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch public People.cn Leader Message Board eldercare messages.")
    parser.add_argument("--keyword", action="append", help="Search keyword. May be repeated.")
    parser.add_argument("--pages", type=int, default=1)
    parser.add_argument("--rows", type=int, default=10)
    parser.add_argument(
        "--position",
        type=int,
        choices=[0, 1],
        default=1,
        help="1 for ministry messages, 0 for local messages.",
    )
    parser.add_argument("--output", type=Path, default=Path("data/raw/people_message_board.csv"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    keywords = args.keyword or DEFAULT_KEYWORDS
    rows: list[dict[str, str]] = []
    seen_tids: set[str] = set()
    for keyword in keywords:
        for item in search_keyword(keyword, pages=args.pages, rows=args.rows, position=args.position):
            tid = str(item.get("tid") or "")
            if not tid or tid in seen_tids:
                continue
            seen_tids.add(tid)
            full = fetch_thread(tid)
            row = to_row(item, full)
            if row["text"] and is_eldercare_related(row):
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
