from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - exercised only before setup
    load_dotenv = None


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
ANALYSIS_DIR = DATA_DIR / "analysis"
DATASET_PATH = ANALYSIS_DIR / "eldercare_comments_valid.csv"
EMBEDDINGS_PATH = ANALYSIS_DIR / "eldercare_needs_embeddings.npy"
METADATA_PATH = ANALYSIS_DIR / "eldercare_needs_metadata.jsonl"
MANIFEST_PATH = ANALYSIS_DIR / "eldercare_needs_embedding_manifest.json"

EMBEDDING_MODEL = ""
EMBEDDING_ENDPOINT = "https://ark.cn-beijing.volces.com/api/v3/embeddings/multimodal"
DEFAULT_TOP_K = 8
_ENV_LOADED = False


def load_environment() -> None:
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    if load_dotenv is not None:
        load_dotenv(PROJECT_ROOT / ".env", override=True)
    else:
        env_path = PROJECT_ROOT / ".env"
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or "=" not in stripped:
                    continue
                key, value = stripped.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    _ENV_LOADED = True


def ark_api_key() -> str:
    load_environment()
    return os.getenv("ARK_API_KEY", "").strip()


def ark_api_keys() -> list[str]:
    load_environment()
    keys: list[str] = []
    primary = os.getenv("ARK_API_KEY", "").strip()
    if primary:
        keys.append(primary)
    for key in os.getenv("ARK_API_KEYS", "").split(","):
        cleaned = key.strip()
        if cleaned and cleaned not in keys:
            keys.append(cleaned)
    return keys


def ark_model() -> str:
    load_environment()
    return os.getenv("ARK_MODEL", os.getenv("ARK_ENDPOINT_ID", "")).strip()


def ark_pro_model() -> str:
    load_environment()
    return os.getenv("ARK_MODEL_PRO", "").strip()


def ark_embedding_model() -> str:
    load_environment()
    return os.getenv("ARK_EMBEDDING_MODEL", EMBEDDING_MODEL).strip() or EMBEDDING_MODEL


def ark_embedding_endpoint() -> str:
    load_environment()
    return (
        os.getenv("ARK_EMBEDDING_ENDPOINT", EMBEDDING_ENDPOINT).strip()
        or EMBEDDING_ENDPOINT
    )


def ark_base_url() -> str:
    load_environment()
    return (
        os.getenv("ARK_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3").strip()
        or "https://ark.cn-beijing.volces.com/api/v3"
    )


def _env_int(name: str, default: int, minimum: int) -> int:
    load_environment()
    raw = os.getenv(name, str(default)).strip()
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, value)


def ark_timeout_seconds() -> int:
    return _env_int("ARK_TIMEOUT_SECONDS", 300, 20)


def ark_max_retries() -> int:
    return _env_int("ARK_MAX_RETRIES", 5, 1)


def ark_embedding_concurrency() -> int:
    return _env_int("ARK_EMBEDDING_CONCURRENCY", 8, 1)


def ark_embedding_max_chars() -> int:
    return _env_int("ARK_EMBEDDING_MAX_CHARS", 6000, 200)
