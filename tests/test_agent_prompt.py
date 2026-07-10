from types import SimpleNamespace

from src.agent import build_prompt, response_text_delta


def test_prompt_contains_persona_question_and_evidence():
    results = [
        {
            "rank": 1,
            "score": 0.9,
            "source": "community survey",
            "source_type": "questionnaire",
            "topic": "home safety",
            "clean_text": "The older adult needs help with bathing, fall prevention, and emergency response.",
        }
    ]
    prompt = build_prompt(
        "What home-care needs appear in the evidence?",
        "Older adult living alone",
        results,
    )
    assert "Older adult living alone" in prompt
    assert "home-care needs" in prompt
    assert "fall prevention" in prompt
    assert "不强制固定章节" in prompt
    assert "开头先用一小段话简要总结" in prompt
    assert "Markdown 表格" in prompt
    assert "结尾必须提出" in prompt


def test_app_retrofit_prompt_uses_distinct_sections():
    results = [
        {
            "rank": 1,
            "score": 0.8,
            "source": "app store",
            "source_type": "app_review",
            "topic": "老来健康",
            "clean_text": "人脸认证反复失败，老人无法完成操作。",
        }
    ]
    prompt = build_prompt(
        "如何改造认证流程？",
        "General eldercare needs analyst",
        results,
        mode="app_retrofit",
    )
    assert "小程序改造 Agent" in prompt
    assert "不强制固定章节" in prompt
    assert "改造任务" in prompt
    assert "不得使用连续段落或列表代替" in prompt
    assert "证据局限" not in prompt
    assert "局限" not in prompt


def test_needs_prompt_has_no_limitation_instruction():
    prompt = build_prompt(
        "有哪些主要需求？",
        "General eldercare needs analyst",
        [
            {
                "rank": 1,
                "score": 0.8,
                "source": "consultation",
                "source_type": "public_consultation",
                "topic": "养老服务",
                "clean_text": "希望增加居家照护服务。",
            }
        ],
    )
    assert "证据局限" not in prompt
    assert "局限" not in prompt


def test_prompt_disallows_external_sources():
    prompt = build_prompt(
        "结合评论提出建议",
        "General eldercare needs analyst",
        [
            {
                "rank": 1,
                "score": 0.8,
                "source": "consultation",
                "source_type": "public_consultation",
                "topic": "养老服务",
                "clean_text": "希望增加居家照护服务。",
            }
        ],
    )
    assert "仅使用下方检索内容" in prompt
    assert "联网搜索" not in prompt


def test_response_text_delta_supports_sdk_events_and_dicts():
    assert (
        response_text_delta(
            SimpleNamespace(type="response.output_text.delta", delta="流式")
        )
        == "流式"
    )
    assert (
        response_text_delta(
            {"type": "response.output_text.delta", "delta": "输出"}
        )
        == "输出"
    )
    assert response_text_delta(SimpleNamespace(type="response.completed")) == ""
