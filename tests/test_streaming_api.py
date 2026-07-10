from fastapi.testclient import TestClient

import app as app_module


def test_ask_stream_returns_model_chunks(monkeypatch):
    results = [
        {
            "rank": 1,
            "score": 0.9,
            "source": "community survey",
            "source_type": "questionnaire",
            "topic": "home safety",
            "date": "2026-01-01",
            "clean_text": "The older adult needs fall prevention and emergency response.",
        }
    ]

    monkeypatch.setattr(app_module, "load_index", lambda mode="eldercare_needs": ("embeddings", ["record"]))
    monkeypatch.setattr(app_module, "search", lambda question, embeddings, records, top_k: results)
    monkeypatch.setattr(
        app_module,
        "generate_answer_stream",
        lambda question, persona, evidence, mode="eldercare_needs", llm_model="deepseek_v4_flash": iter(["hello ", "world"]),
    )

    client = TestClient(app_module.app)
    with client.stream(
        "POST",
        "/api/ask/stream",
        json={"question": "What eldercare needs appear?", "top_k": 50},
    ) as response:
        assert response.status_code == 200
        assert "".join(response.iter_text()) == "hello world"


def test_ask_stream_uses_provided_evidence_without_retrieval(monkeypatch):
    captured = {}

    def fail_load_index(mode="eldercare_needs"):
        raise AssertionError("load_index should not run when evidence is provided")

    def fake_stream(
        question,
        persona,
        evidence,
        mode="eldercare_needs",
        llm_model="deepseek_v4_flash",
    ):
        captured["evidence"] = evidence
        captured["mode"] = mode
        captured["llm_model"] = llm_model
        return iter(["ok"])

    monkeypatch.setattr(app_module, "load_index", fail_load_index)
    monkeypatch.setattr(app_module, "generate_answer_stream", fake_stream)

    client = TestClient(app_module.app)
    with client.stream(
        "POST",
        "/api/ask/stream",
        json={
            "question": "What eldercare needs appear?",
            "top_k": 50,
            "evidence": [
                {
                    "rank": 1,
                    "score": 0.9,
                    "source": "hotline",
                    "source_type": "complaint",
                    "topic": "access",
                    "date": "2026-01-02",
                    "clean_text": "Families wanted clearer community care access information.",
                }
            ],
        },
    ) as response:
        assert response.status_code == 200
        assert "".join(response.iter_text()) == "ok"

    assert captured["evidence"] == [
        {
            "rank": 1,
            "score": 0.9,
            "source": "hotline",
            "source_type": "complaint",
            "topic": "access",
            "date": "2026-01-02",
            "clean_text": "Families wanted clearer community care access information.",
        }
    ]
    assert captured["mode"] == "eldercare_needs"
    assert captured["llm_model"] == "deepseek_v4_flash"


def test_ask_uses_app_retrofit_mode_index(monkeypatch):
    captured = {}
    results = [
        {
            "rank": 1,
            "score": 0.8,
            "source": "apple_app_store",
            "source_type": "app_review",
            "topic": "老来健康",
            "clean_text": "登录失败。",
        }
    ]

    def fake_load_index(mode="eldercare_needs"):
        captured["mode"] = mode
        return "embeddings", ["record"]

    monkeypatch.setattr(app_module, "load_index", fake_load_index)
    monkeypatch.setattr(app_module, "search", lambda question, embeddings, records, top_k: results)

    client = TestClient(app_module.app)
    response = client.post(
        "/api/ask",
        json={
            "question": "登录流程如何改造？",
            "mode": "app_retrofit",
            "top_k": 50,
            "generate": False,
        },
    )
    assert response.status_code == 200
    assert captured["mode"] == "app_retrofit"


def test_models_endpoint_lists_flash_and_pro():
    client = TestClient(app_module.app)
    response = client.get("/api/models")
    assert response.status_code == 200
    data = response.json()
    keys = {model["key"] for model in data["models"]}
    assert keys == {"deepseek_v4_flash", "deepseek_v4_pro"}
    pro = next(model for model in data["models"] if model["key"] == "deepseek_v4_pro")
    assert "web_search" not in pro


def test_status_defaults_to_thirty_packaged_comments(monkeypatch):
    monkeypatch.setattr(app_module, "load_index", lambda mode="eldercare_needs": (
        type("Embeddings", (), {"shape": (1, 2048)})(),
        [type("Record", (), {"source": "source", "topic": "topic"})()],
    ))
    client = TestClient(app_module.app)
    response = client.get("/api/status")
    assert response.status_code == 200
    data = response.json()
    assert data["packaged_comments_default"] == 30


def test_packaged_comment_count_must_be_multiple_of_ten():
    client = TestClient(app_module.app)
    response = client.post(
        "/api/ask",
        json={"question": "test", "top_k": 25, "generate": False},
    )
    assert response.status_code == 422
