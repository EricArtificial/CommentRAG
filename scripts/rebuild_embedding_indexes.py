from __future__ import annotations

from src.agent_modes import AGENT_MODES
from src.config import ark_embedding_model
from src.retrieval import build_or_load_index


def main() -> None:
    model_name = ark_embedding_model()
    for mode in AGENT_MODES.values():
        print(f"Rebuilding {mode.label}: {mode.dataset_path}", flush=True)
        embeddings, records = build_or_load_index(
            csv_path=mode.dataset_path,
            embeddings_path=mode.embeddings_path,
            metadata_path=mode.metadata_path,
            manifest_path=mode.manifest_path,
            model_name=model_name,
            force_rebuild=True,
        )
        print(
            f"Completed {mode.key}: records={len(records)}, shape={embeddings.shape}",
            flush=True,
        )


if __name__ == "__main__":
    main()
