from __future__ import annotations

from pathlib import Path
from typing import Any

import streamlit.components.v1 as components


_COMPONENT_PATH = Path(__file__).resolve().parents[1] / "frontend" / "chat_composer"
_chat_composer = components.declare_component("chat_composer", path=str(_COMPONENT_PATH))


def chat_composer(
    placeholder: str,
    personas: list[dict[str, str]],
    default_persona: str,
    key: str = "chat_composer",
) -> dict[str, Any] | None:
    value = _chat_composer(
        placeholder=placeholder,
        personas=personas,
        default_persona=default_persona,
        key=key,
        default=None,
    )
    if isinstance(value, dict):
        return value
    return None
