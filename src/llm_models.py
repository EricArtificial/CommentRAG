from __future__ import annotations

from dataclasses import dataclass

from src.config import ark_model, ark_pro_model


@dataclass(frozen=True)
class LLMModel:
    key: str
    label: str
    description: str
    endpoint_id: str
    api_style: str


DEFAULT_LLM_MODEL = "deepseek_v4_flash"


def llm_models() -> dict[str, LLMModel]:
    return {
        "deepseek_v4_flash": LLMModel(
            key="deepseek_v4_flash",
            label="DeepSeek-V4 Flash",
            description="响应更快，使用知识库生成回答",
            endpoint_id=ark_model(),
            api_style="chat_completions",
        ),
        "deepseek_v4_pro": LLMModel(
            key="deepseek_v4_pro",
            label="DeepSeek-V4 Pro",
            description="更强推理能力",
            endpoint_id=ark_pro_model(),
            api_style="responses",
        ),
    }


def get_llm_model(key: str) -> LLMModel:
    models = llm_models()
    return models.get(key, models[DEFAULT_LLM_MODEL])
