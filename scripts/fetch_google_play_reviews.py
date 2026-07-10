from __future__ import annotations

import argparse
import csv
import time
from pathlib import Path

from google_play_scraper import Sort, reviews


DEFAULT_APPS = [
    ("us", "en", "com.care.android.careview.providerapp", "Care.com: Find Caregiver Jobs"),
    ("us", "en", "com.care.android.careview", "Care.com: Hire Caregivers"),
    ("us", "en", "com.homecare.caregiverapp", "HomeCare.com: Senior Care Jobs"),
    ("us", "en", "com.careheroes.caregiver.PaidCareGiver", "Care Heroes: Paid Caregiver"),
    ("us", "en", "com.ianacare.ianacare", "ianacare - Caregiving Support"),
    ("us", "en", "com.helpathome.caregiver", "Help at Home Caregiver Connect"),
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


def parse_app(value: str) -> tuple[str, str, str, str]:
    parts = value.split(":", 3)
    if len(parts) != 4:
        raise argparse.ArgumentTypeError(
            "Use country:lang:package:app_name, e.g. us:en:com.homecare.caregiverapp:HomeCare.com"
        )
    return parts[0], parts[1], parts[2], parts[3]


def fetch_app_reviews(country: str, lang: str, app_id: str, app_name: str, count: int) -> list[dict[str, str]]:
    try:
        result, _ = reviews(
            app_id,
            lang=lang,
            country=country,
            sort=Sort.NEWEST,
            count=count,
            filter_score_with=None,
        )
    except Exception as exc:
        print(f"warning: skipped {country}:{app_id}:{app_name} error={exc}")
        return []

    rows: list[dict[str, str]] = []
    for item in result:
        text = str(item.get("content") or "").strip()
        if not text:
            continue
        review_id = str(item.get("reviewId") or "")
        date_value = item.get("at")
        rows.append(
            {
                "item_id": review_id or f"{country}-{app_id}-{len(rows)}",
                "source": "google_play",
                "source_type": "app_review",
                "date": date_value.isoformat() if hasattr(date_value, "isoformat") else str(date_value or ""),
                "author_or_group": str(item.get("userName") or ""),
                "topic": app_name,
                "text": text,
                "rating": str(item.get("score") or ""),
                "title": "",
                "url": f"https://play.google.com/store/apps/details?id={app_id}",
                "country": country,
                "app_id": app_id,
                "app_name": app_name,
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch public Google Play reviews for eldercare and caregiving apps.")
    parser.add_argument(
        "--app",
        action="append",
        type=parse_app,
        help="App spec in country:lang:package:app_name format. May be repeated.",
    )
    parser.add_argument("--count", type=int, default=100, help="Maximum reviews per app.")
    parser.add_argument("--output", type=Path, default=Path("data/raw/google_play_reviews.csv"))
    args = parser.parse_args()

    apps = args.app or DEFAULT_APPS
    all_rows: list[dict[str, str]] = []
    for country, lang, app_id, app_name in apps:
        all_rows.extend(fetch_app_reviews(country, lang, app_id, app_name, count=args.count))
        time.sleep(0.7)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(all_rows)

    print(f"wrote={args.output}")
    print(f"rows={len(all_rows)}")


if __name__ == "__main__":
    main()
