from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import DATASET_PATH
from src.data_pipeline import load_comments, source_fingerprint
from src.personas import persona_names


def main() -> None:
    records = load_comments(DATASET_PATH)
    print(f"dataset={DATASET_PATH.name}")
    print(f"records={len(records)}")
    print(f"source_sha256={source_fingerprint(DATASET_PATH)}")
    print(f"personas={len(persona_names())}")
    print(f"first_comment={records[0].clean_text[:120]}")


if __name__ == "__main__":
    main()
