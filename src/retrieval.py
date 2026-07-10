from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path

import numpy as np

from src.config import (
    DATASET_PATH,
    EMBEDDINGS_PATH,
    MANIFEST_PATH,
    METADATA_PATH,
    ark_api_keys,
    ark_embedding_concurrency,
    ark_embedding_endpoint,
    ark_embedding_max_chars,
    ark_embedding_model,
    ark_max_retries,
    ark_timeout_seconds,
)
from src.data_pipeline import (
    NeedRecord,
    load_comments,
    read_metadata,
    source_fingerprint,
    write_metadata,
)


class MissingEmbeddingDependencyError(RuntimeError):
    pass


def _embedding_request(text: str, model_name: str, api_key: str) -> np.ndarray:
    payload = json.dumps(
        {
            "model": model_name,
            "input": [{"type": "text", "text": text[:ark_embedding_max_chars()]}],
        },
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        ark_embedding_endpoint(),
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=ark_timeout_seconds()) as response:
        body = json.loads(response.read().decode("utf-8"))
    try:
        vector = body["data"]["embedding"]
    except (KeyError, TypeError) as exc:
        raise RuntimeError(f"Unexpected Ark embedding response: {body}") from exc
    return np.asarray(vector, dtype="float32")


def _embed_one(text: str, model_name: str, key_offset: int = 0) -> np.ndarray:
    if not model_name.strip():
        raise MissingEmbeddingDependencyError(
            "ARK_EMBEDDING_MODEL is missing. Add your Ark embedding endpoint id to `.env`."
        )
    keys = ark_api_keys()
    if not keys:
        raise MissingEmbeddingDependencyError(
            "ARK_API_KEY is missing. Add it to `.env` to use Ark embeddings."
        )
    last_error: Exception | None = None
    max_retries = ark_max_retries()
    for attempt in range(max_retries):
        api_key = keys[(key_offset + attempt) % len(keys)]
        try:
            return _embedding_request(text, model_name, api_key)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, RuntimeError) as exc:
            last_error = exc
            if attempt + 1 < max_retries:
                time.sleep(min(2**attempt, 8))
    raise RuntimeError(f"Ark embedding request failed after {max_retries} attempts: {last_error}")


def embed_texts(texts: list[str], model_name: str) -> np.ndarray:
    if not texts:
        return np.empty((0, 0), dtype="float32")
    vectors: list[np.ndarray | None] = [None] * len(texts)
    completed = 0
    with ThreadPoolExecutor(max_workers=ark_embedding_concurrency()) as executor:
        futures = {
            executor.submit(_embed_one, text, model_name, index): index
            for index, text in enumerate(texts)
        }
        for future in as_completed(futures):
            index = futures[future]
            vectors[index] = future.result()
            completed += 1
            if completed == len(texts) or completed % 100 == 0:
                print(f"Ark embeddings: {completed}/{len(texts)}", flush=True)
    matrix = np.vstack([vector for vector in vectors if vector is not None]).astype("float32")
    if matrix.shape[0] != len(texts):
        raise RuntimeError("Ark embedding result count does not match input text count.")
    return _normalize(matrix).astype("float32")


def _normalize(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return matrix / norms


def _manifest_matches(csv_path: Path, manifest_path: Path, model_name: str) -> bool:
    if not manifest_path.exists():
        return False
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    return (
        manifest.get("source_sha256") == source_fingerprint(csv_path)
        and manifest.get("embedding_model") == model_name
        and manifest.get("embedding_provider") == "ark_multimodal"
    )


def build_or_load_index(
    csv_path: Path = DATASET_PATH,
    embeddings_path: Path = EMBEDDINGS_PATH,
    metadata_path: Path = METADATA_PATH,
    manifest_path: Path = MANIFEST_PATH,
    model_name: str | None = None,
    force_rebuild: bool = False,
) -> tuple[np.ndarray, list[NeedRecord]]:
    model_name = model_name or ark_embedding_model()
    can_reuse = (
        not force_rebuild
        and embeddings_path.exists()
        and metadata_path.exists()
        and _manifest_matches(csv_path, manifest_path, model_name)
    )
    if can_reuse:
        return np.load(embeddings_path), read_metadata(metadata_path)

    records = load_comments(csv_path)
    texts = [record.clean_text for record in records]
    embeddings = embed_texts(texts, model_name=model_name)

    embeddings_path.parent.mkdir(parents=True, exist_ok=True)
    np.save(embeddings_path, embeddings)
    write_metadata(records, metadata_path)
    manifest = {
        "source_csv": str(csv_path),
        "source_sha256": source_fingerprint(csv_path),
        "embedding_model": model_name,
        "embedding_provider": "ark_multimodal",
        "embedding_endpoint": ark_embedding_endpoint(),
        "embedding_dimension": int(embeddings.shape[1]),
        "record_count": len(records),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return embeddings, records


def embed_query(query: str, model_name: str | None = None) -> np.ndarray:
    resolved_model = model_name or ark_embedding_model()
    return _normalize(_embed_one(query, resolved_model).reshape(1, -1))[0].astype("float32")


def search(
    query: str,
    embeddings: np.ndarray,
    records: list[NeedRecord],
    top_k: int,
    model_name: str | None = None,
) -> list[dict]:
    if embeddings.shape[0] != len(records):
        raise ValueError("Embedding matrix and metadata length do not match.")
    query_embedding = embed_query(query, model_name=model_name)
    scores = _normalize(embeddings) @ query_embedding
    top_indices = np.argsort(scores)[::-1][:top_k]

    results: list[dict] = []
    for rank, idx in enumerate(top_indices, start=1):
        record = records[int(idx)]
        item = asdict(record)
        item["rank"] = rank
        item["score"] = float(scores[int(idx)])
        results.append(item)
    return results
