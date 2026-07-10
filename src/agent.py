from __future__ import annotations

import time
from collections.abc import Iterator
from textwrap import dedent

from src.config import (
    ark_api_keys,
    ark_base_url,
    ark_max_retries,
    ark_timeout_seconds,
)
from src.llm_models import DEFAULT_LLM_MODEL, get_llm_model
from src.personas import get_persona
from src.agent_modes import DEFAULT_AGENT_MODE, get_agent_mode


class MissingArkConfigError(RuntimeError):
    pass


def response_text_delta(event: object) -> str:
    if isinstance(event, dict):
        if event.get("type") == "response.output_text.delta":
            return str(event.get("delta") or "")
        return ""
    if getattr(event, "type", "") == "response.output_text.delta":
        return str(getattr(event, "delta", "") or "")
    return ""


def format_evidence(results: list[dict]) -> str:
    lines: list[str] = []
    for item in results:
        snippet = item["clean_text"]
        if len(snippet) > 550:
            snippet = snippet[:547].rstrip() + "..."
        source = item.get("source") or "unknown source"
        source_type = item.get("source_type") or "unspecified type"
        topic = item.get("topic") or "unlabeled"
        date = item.get("date") or "undated"
        lines.append(
            dedent(
                f"""
                [{item['rank']}] score={item['score']:.3f}
                source="{source}"
                source_type="{source_type}"
                topic="{topic}"
                date="{date}"
                text="{snippet}"
                """
            ).strip()
        )
    return "\n\n".join(lines)


def build_prompt(
    question: str,
    persona_name: str,
    results: list[dict],
    mode: str = DEFAULT_AGENT_MODE,
) -> str:
    persona = get_persona(persona_name)
    agent_mode = get_agent_mode(mode)
    evidence = format_evidence(results)
    return dedent(
        f"""
        你是{agent_mode.prompt_role}。

        Persona: {persona.name}
        Persona description: {persona.description}
        Voice instruction: {persona.voice}

        仅使用下方检索内容，不得把没有内容支持的推测写成事实。
        不提供医疗诊断、治疗指令、法律意见或投资理财建议。
        提炼重复问题时合并表达，但保留重要的少数意见。

        User question:
        {question}

        Retrieved evidence:
        {evidence}

        请使用中文 Markdown 自然回答，回答开头先用一小段话简要总结。
        如果回答中包含多项需求、痛点、问题、建议、服务措施或改造任务，
        须使用 Markdown 表格逐项展示。
        表格列名应根据问题自然设置，确保每一项内容清晰、可比较。
        回答结尾须提出具体、可执行的改进建议或改造建议。
        """
    ).strip()


def generate_answer_stream(
    question: str,
    persona_name: str,
    results: list[dict],
    mode: str = DEFAULT_AGENT_MODE,
    llm_model: str = DEFAULT_LLM_MODEL,
) -> Iterator[str]:
    api_keys = ark_api_keys()
    if not api_keys:
        raise MissingArkConfigError(
            "ARK_API_KEY is missing. Add it to a local `.env` file to enable answer generation."
        )

    model_config = get_llm_model(llm_model)
    if not model_config.endpoint_id:
        raise MissingArkConfigError(
            f"The endpoint for {model_config.label} is missing."
        )

    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover - setup state dependent
        raise RuntimeError(
            "Install openai before using Doubao Ark: `pip install -r requirements.txt`."
        ) from exc

    prompt = build_prompt(
        question,
        persona_name,
        results,
        mode=mode,
    )
    last_error: Exception | None = None
    timeout_seconds = ark_timeout_seconds()
    max_retries = ark_max_retries()

    for api_key in api_keys:
        for attempt in range(1, max_retries + 1):
            emitted = False
            try:
                client = OpenAI(
                    base_url=ark_base_url(),
                    api_key=api_key,
                    timeout=timeout_seconds,
                    max_retries=0,
                )
                if model_config.api_style == "responses":
                    stream = client.responses.create(
                        model=model_config.endpoint_id,
                        input=[{"role": "user", "content": prompt}],
                        stream=True,
                    )
                    for event in stream:
                        text = response_text_delta(event)
                        if text:
                            emitted = True
                            yield text
                else:
                    stream = client.chat.completions.create(
                        model=model_config.endpoint_id,
                        messages=[
                            {"role": "system", "content": "你是人工智能助手。请始终使用中文回答。"},
                            {"role": "user", "content": prompt},
                        ],
                        stream=True,
                    )
                    for chunk in stream:
                        if not chunk.choices:
                            continue
                        text = chunk.choices[0].delta.content or ""
                        if text:
                            emitted = True
                            yield text
                return
            except Exception as exc:
                last_error = exc
                if emitted:
                    raise
                if attempt < max_retries:
                    time.sleep(min(2 ** (attempt - 1), 8))

    if last_error is not None:
        raise RuntimeError(f"Doubao Ark streaming failed for all configured keys: {last_error}")
    yield "Doubao Ark returned an empty response."


def generate_answer(
    question: str,
    persona_name: str,
    results: list[dict],
    mode: str = DEFAULT_AGENT_MODE,
    llm_model: str = DEFAULT_LLM_MODEL,
) -> str:
    return "".join(
        generate_answer_stream(
            question,
            persona_name,
            results,
            mode=mode,
            llm_model=llm_model,
        )
    )
