from __future__ import annotations

from functools import lru_cache
import csv
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from src.agent import MissingArkConfigError, generate_answer, generate_answer_stream
from src.agent_modes import AGENT_MODES, DEFAULT_AGENT_MODE, get_agent_mode
from src.config import PROJECT_ROOT, ark_embedding_model
from src.llm_models import DEFAULT_LLM_MODEL, get_llm_model, llm_models
from src.personas import PERSONAS
from src.retrieval import MissingEmbeddingDependencyError, build_or_load_index, search


app = FastAPI(title="Eldercare Needs Agent")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

MIN_PACKAGED_COMMENTS = 10
MAX_PACKAGED_COMMENTS = 200
DEFAULT_PACKAGED_COMMENTS = 30


THEME_KEYWORDS = {
    "home and daily living": ("home", "daily", "meal", "clean", "bath", "居家", "生活", "助餐", "家政"),
    "health and chronic care": ("medical", "doctor", "medicine", "rehabilitation", "clinic", "医疗", "慢病", "康复", "用药"),
    "safety and emergency response": ("fall", "emergency", "alarm", "safety", "跌倒", "急救", "安全", "呼叫"),
    "family and social support": ("family", "caregiver", "lonely", "community", "家属", "子女", "孤独", "社区"),
    "cost and policy access": ("cost", "price", "subsidy", "insurance", "费用", "补贴", "医保", "价格"),
}


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    mode: str = DEFAULT_AGENT_MODE
    persona: str = "General eldercare needs analyst"
    llm_model: str = DEFAULT_LLM_MODEL
    top_k: int = Field(
        DEFAULT_PACKAGED_COMMENTS,
        ge=MIN_PACKAGED_COMMENTS,
        le=MAX_PACKAGED_COMMENTS,
        multiple_of=10,
    )
    generate: bool = True
    evidence: Optional[list[dict[str, Any]]] = None


class AskResponse(BaseModel):
    answer: str
    results: list[dict[str, Any]]
    generated: bool
    status: str


@lru_cache(maxsize=len(AGENT_MODES))
def load_index(mode: str = DEFAULT_AGENT_MODE):
    config = get_agent_mode(mode)
    return build_or_load_index(
        csv_path=config.dataset_path,
        embeddings_path=config.embeddings_path,
        metadata_path=config.metadata_path,
        manifest_path=config.manifest_path,
        model_name=ark_embedding_model(),
    )


def frontend_file(name: str) -> FileResponse:
    path = Path(PROJECT_ROOT / name)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"{name} not found")
    return FileResponse(path)


def dataset_summary(path: Path) -> dict[str, int]:
    if not path.exists():
        return {"records": 0, "sources": 0}
    sources: set[str] = set()
    records = 0
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            records += 1
            source = (row.get("source") or "").strip()
            if source:
                sources.add(source)
    return {"records": records, "sources": len(sources)}


def mode_payload(mode) -> dict[str, Any]:
    summary = dataset_summary(mode.dataset_path)
    return {
        "key": mode.key,
        "label": mode.label,
        "description": mode.description,
        "placeholder": mode.placeholder,
        "welcome": mode.welcome,
        "sample_questions": list(mode.sample_questions),
        "dataset_records": summary["records"],
        "dataset_sources": summary["sources"],
    }


def build_local_answer(
    question: str,
    results: list[dict[str, Any]],
    reason: str | None = None,
    mode: str = DEFAULT_AGENT_MODE,
) -> str:
    mode_config = get_agent_mode(mode)
    theme_counts: list[tuple[str, int]] = []
    for theme, keywords in THEME_KEYWORDS.items():
        count = 0
        for item in results:
            text = " ".join(
                [
                    str(item.get("clean_text", "")),
                    str(item.get("topic", "")),
                    str(item.get("source", "")),
                    str(item.get("source_type", "")),
                ]
            ).lower()
            if any(keyword in text for keyword in keywords):
                count += 1
        if count:
            theme_counts.append((theme, count))
    theme_counts.sort(key=lambda pair: pair[1], reverse=True)

    theme_text = (
        ", ".join(f"{theme} ({count})" for theme, count in theme_counts[:3])
        if theme_counts
        else mode_config.label
    )
    top_lines = []
    for index, item in enumerate(results[:5], start=1):
        snippet = " ".join(str(item.get("clean_text") or item.get("text") or "").split())
        if len(snippet) > 180:
            snippet = snippet[:177].rstrip() + "..."
        source = item.get("source") or "unknown source"
        topic = item.get("topic") or "unlabeled"
        top_lines.append(f"{index}. [{source} / {topic}] {snippet}")

    prefix = ""
    if reason:
        prefix = (
            "Doubao Ark answer generation is temporarily unavailable, so this is a local retrieval summary.\n"
            f"Reason: {reason}\n\n"
        )

    return (
        f"{prefix}"
        "直接回答\n"
        f"For the question \"{question}\", semantic retrieval completed successfully. "
        f"当前使用“{mode_config.label}”知识库和方舟向量缓存完成检索。\n\n"
        f"{mode_config.output_sections[1]}\n"
        f"The strongest retrieved themes are: {theme_text}.\n\n"
        "主要检索证据\n"
        + "\n".join(top_lines)
    )


def compact_evidence(
    results: list[dict[str, Any]],
    limit: int | None = None,
) -> list[dict[str, Any]]:
    compact: list[dict[str, Any]] = []
    selected = results if limit is None else results[:limit]
    for index, item in enumerate(selected, start=1):
        text = " ".join(str(item.get("clean_text") or item.get("text") or "").split())
        compact.append(
            {
                "rank": int(item.get("rank") or index),
                "score": float(item.get("score") or 0),
                "source": item.get("source") or "",
                "source_type": item.get("source_type") or "",
                "topic": item.get("topic") or "",
                "date": item.get("date") or "",
                "clean_text": text,
            }
        )
    return compact


def is_model_demand_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return "503" in text or "unavailable" in text or "high demand" in text


def is_transport_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return (
        "eof occurred in violation of protocol" in text
        or "_ssl.c" in text
        or "ssl" in text
        or "connection" in text
        or "timeout" in text
    )


@app.get("/")
def index() -> FileResponse:
    return frontend_file("index.html")


@app.get("/style.css")
def style() -> FileResponse:
    return frontend_file("style.css")


@app.get("/script.js")
def script() -> FileResponse:
    return frontend_file("script.js")


@app.get("/api/personas")
def personas() -> dict[str, Any]:
    return {
        "personas": [
            {
                "value": persona.name,
                "label": persona.name.replace(" eldercare", "").replace("General ", "General"),
                "description": persona.description,
            }
            for persona in PERSONAS.values()
        ]
    }


@app.get("/api/modes")
def modes() -> dict[str, Any]:
    return {
        "default": DEFAULT_AGENT_MODE,
        "modes": [mode_payload(mode) for mode in AGENT_MODES.values()],
    }


@app.get("/api/models")
def models() -> dict[str, Any]:
    return {
        "default": DEFAULT_LLM_MODEL,
        "models": [
            {
                "key": model.key,
                "label": model.label,
                "description": model.description,
                "available": bool(model.endpoint_id),
            }
            for model in llm_models().values()
        ],
    }


@app.get("/api/status")
def status(mode: str = DEFAULT_AGENT_MODE) -> dict[str, Any]:
    mode_config = get_agent_mode(mode)
    try:
        embeddings, records = load_index(mode_config.key)
    except MissingEmbeddingDependencyError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {
        "comments": len(records),
        "embedding_rows": int(embeddings.shape[0]),
        "sources": len({record.source for record in records if record.source}),
        "topics": len({record.topic for record in records if record.topic}),
        "embedding_model": ark_embedding_model(),
        "embedding_dimension": int(embeddings.shape[1]),
        "mode": mode_config.key,
        "mode_label": mode_config.label,
        "packaged_comments_min": MIN_PACKAGED_COMMENTS,
        "packaged_comments_max": MAX_PACKAGED_COMMENTS,
        "packaged_comments_default": DEFAULT_PACKAGED_COMMENTS,
    }


@app.post("/api/ask", response_model=AskResponse)
def ask(payload: AskRequest) -> AskResponse:
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    try:
        mode_config = get_agent_mode(payload.mode)
        embeddings, records = load_index(mode_config.key)
        results = search(question, embeddings, records, top_k=payload.top_k)
    except MissingEmbeddingDependencyError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if not payload.generate:
        return AskResponse(
            answer="Embedding and retrieval completed. Answer generation was disabled.",
            results=results,
            generated=False,
            status="retrieved",
        )

    try:
        answer = generate_answer(
            question,
            payload.persona,
            results,
            mode=mode_config.key,
            llm_model=get_llm_model(payload.llm_model).key,
        )
        return AskResponse(answer=answer, results=results, generated=True, status="generated")
    except MissingArkConfigError as exc:
        return AskResponse(
            answer=(
                f"{exc}\n\nEmbedding and retrieval completed. "
                "Add ARK_API_KEY and ARK_MODEL to `.env` to generate the final grounded answer."
            ),
            results=results,
            generated=False,
            status="retrieved_without_key",
        )
    except Exception as exc:
        if is_model_demand_error(exc):
            return AskResponse(
                answer=build_local_answer(
                    question,
                    results,
                    "Doubao Ark reported temporary high demand. Please try generated answers again later.",
                    mode=mode_config.key,
                ),
                results=results,
                generated=False,
                status="retrieved_generation_unavailable",
            )
        if is_transport_error(exc):
            return AskResponse(
                answer=build_local_answer(
                    question,
                    results,
                    (
                        "Doubao Ark streaming timed out or the network connection was interrupted. "
                        "Embedding and retrieval completed, and the summary below is generated locally from retrieved evidence. "
                        "If this repeats, retry later or increase ARK_TIMEOUT_SECONDS in `.env`."
                    ),
                    mode=mode_config.key,
                ),
                results=results,
                generated=False,
                status="retrieved_generation_transport_error",
            )
        return AskResponse(
            answer=build_local_answer(
                question,
                results,
                f"Answer generation failed: {exc}",
                mode=mode_config.key,
            ),
            results=results,
            generated=False,
            status="generation_failed",
        )


@app.post("/api/ask/stream")
def ask_stream(payload: AskRequest) -> StreamingResponse:
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    if payload.evidence:
        results = compact_evidence(payload.evidence, limit=payload.top_k)
    else:
        try:
            mode_config = get_agent_mode(payload.mode)
            embeddings, records = load_index(mode_config.key)
            results = search(question, embeddings, records, top_k=payload.top_k)
        except MissingEmbeddingDependencyError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        results = compact_evidence(results, limit=payload.top_k)

    def stream_answer():
        emitted = False
        try:
            for chunk in generate_answer_stream(
                question,
                payload.persona,
                results,
                mode=get_agent_mode(payload.mode).key,
                llm_model=get_llm_model(payload.llm_model).key,
            ):
                if chunk:
                    emitted = True
                    yield chunk
        except MissingArkConfigError as exc:
            yield (
                f"{exc}\n\nEmbedding and retrieval completed. "
                "Add ARK_API_KEY and ARK_MODEL to `.env` to generate the final grounded answer."
            )
        except Exception as exc:
            if emitted:
                yield f"\n\nDoubao Ark stream interrupted: {exc}"
                return
            if is_model_demand_error(exc):
                yield build_local_answer(
                    question,
                    results,
                    "Doubao Ark reported temporary high demand. Please try generated answers again later.",
                    mode=get_agent_mode(payload.mode).key,
                )
                return
            if is_transport_error(exc):
                yield build_local_answer(
                    question,
                    results,
                    (
                        "Doubao Ark streaming timed out or the network connection was interrupted. "
                        "Embedding and retrieval completed, and the summary below is generated locally from retrieved evidence. "
                        "If this repeats, retry later or increase ARK_TIMEOUT_SECONDS in `.env`."
                    ),
                    mode=get_agent_mode(payload.mode).key,
                )
                return
            yield build_local_answer(
                question,
                results,
                f"Answer generation failed: {exc}",
                mode=get_agent_mode(payload.mode).key,
            )

    return StreamingResponse(
        stream_answer(),
        media_type="text/plain; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
