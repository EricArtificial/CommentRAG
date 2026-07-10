from __future__ import annotations

import argparse
import csv
import json
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path


DEFAULT_APPS = [
    ("cn", "1437740545", "安心养老"),
    ("cn", "1465870199", "海淀区居家养老服务端"),
    ("cn", "1367325012", "天鹅到家"),
    ("us", "1090663690", "CareLinx: In-Home Care"),
    ("us", "1367528046", "Care.com Caregiver: Find Jobs"),
    ("us", "1304726452", "WellSky Personal Care"),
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
]


def fetch_json(url: str, retries: int = 3) -> dict:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "FinalMarketEldercareDataset/0.1",
            "Accept": "application/json",
        },
    )
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                return json.loads(response.read().decode("utf-8"))
        except (TimeoutError, socket.timeout, urllib.error.URLError) as exc:
            last_error = exc
            if attempt == retries:
                break
            time.sleep(1.5 * attempt)
    if last_error is not None:
        raise last_error
    raise RuntimeError(f"Failed to fetch {url}")


def fetch_reviews(country: str, app_id: str, app_name: str, pages: int) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for page in range(1, pages + 1):
        url = (
            f"https://itunes.apple.com/{country}/rss/customerreviews/page={page}/"
            f"id={app_id}/sortby=mostrecent/json"
        )
        try:
            payload = fetch_json(url)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                break
            raise
        except (TimeoutError, socket.timeout, urllib.error.URLError) as exc:
            print(f"warning: skipped {country}:{app_id}:{app_name} page={page} error={exc}")
            break

        entries = payload.get("feed", {}).get("entry", [])
        if not entries:
            break

        for entry in entries:
            if not isinstance(entry, dict):
                continue
            content = entry.get("content", {}).get("label", "").strip()
            if not content:
                continue
            review_id = entry.get("id", {}).get("label", "")
            rows.append(
                {
                    "item_id": review_id or f"{country}-{app_id}-{page}-{len(rows)}",
                    "source": "apple_app_store",
                    "source_type": "app_review",
                    "date": entry.get("updated", {}).get("label", ""),
                    "author_or_group": entry.get("author", {}).get("name", {}).get("label", ""),
                    "topic": app_name,
                    "text": content,
                    "rating": entry.get("im:rating", {}).get("label", ""),
                    "title": entry.get("title", {}).get("label", ""),
                    "url": review_id,
                    "country": country,
                    "app_id": app_id,
                    "app_name": app_name,
                }
            )
        time.sleep(0.4)
    return rows


def parse_app(value: str) -> tuple[str, str, str]:
    parts = value.split(":", 2)
    if len(parts) != 3:
        raise argparse.ArgumentTypeError("Use country:app_id:app_name, e.g. cn:1437740545:安心养老")
    return parts[0], parts[1], parts[2]


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch public Apple App Store reviews for eldercare apps.")
    parser.add_argument(
        "--app",
        action="append",
        type=parse_app,
        help="App spec in country:app_id:app_name format. May be repeated.",
    )
    parser.add_argument("--pages", type=int, default=1, help="Review pages per app. Apple RSS returns up to 50 reviews/page.")
    parser.add_argument("--output", type=Path, default=Path("data/raw/app_store_reviews.csv"))
    args = parser.parse_args()

    apps = args.app or DEFAULT_APPS
    all_rows: list[dict[str, str]] = []
    for country, app_id, app_name in apps:
        all_rows.extend(fetch_reviews(country, app_id, app_name, pages=args.pages))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(all_rows)

    print(f"wrote={args.output}")
    print(f"rows={len(all_rows)}")


if __name__ == "__main__":
    main()
