import pandas as pd

from scripts.analyze_eldercare_needs import (
    apply_elder_topic_override,
    assess_app_retrofit_value,
    assess_value,
    classify_audience,
    classify_app_retrofit,
    classify_demands,
    classify_sentiment,
    is_elder_related_topic,
)


def test_family_caregiver_and_multiple_needs_are_detected():
    text = "我妈妈失能后需要上门护理和助餐，但费用太高，希望有补贴。"
    labels = classify_demands(text)
    assert classify_audience(text) == "子女/家庭照护者"
    assert "专业护理与长期照护" in labels
    assert "助餐与营养" in labels
    assert "经济保障与费用负担" in labels


def test_short_generic_review_is_excluded():
    row = pd.Series({"topic": "安心养老", "source_type": "app_review"})
    status, reason, _ = assess_value(row, "垃圾", [])
    assert status == "剔除"
    assert "笼统评价" in reason or "过短" in reason


def test_specific_eldercare_request_is_valid():
    text = "我父亲已经八十岁，行动不便，想申请居家养老上门助浴服务，请问如何办理？"
    row = pd.Series({"topic": "养老服务", "source_type": "public_consultation"})
    status, _, score = assess_value(row, text, classify_demands(text))
    assert status == "核心有效"
    assert score >= 5


def test_rating_drives_sentiment_when_available():
    assert classify_sentiment("服务还可以", "1") == "负向"


def test_elder_related_topic_is_always_recovered_to_valid():
    row = pd.Series({"topic": "天津长护险", "source_type": "app_review"})
    status, reason, labels = apply_elder_topic_override(row, "剔除", "信息不足", [])
    assert is_elder_related_topic(row["topic"])
    assert status == "补充有效"
    assert "topic" in reason
    assert labels


def test_actionable_app_feedback_is_retained_for_retrofit():
    text = "更新以后一直闪退，人脸认证也无法完成，希望增加人工客服入口。"
    labels = classify_app_retrofit(text)
    status, _ = assess_app_retrofit_value(text, labels)
    assert "性能稳定与响应速度" in labels
    assert "身份认证与人脸识别" in labels
    assert status == "核心有效"


def test_generic_app_emotion_is_not_a_retrofit_task():
    status, _ = assess_app_retrofit_value("垃圾", [])
    assert status == "剔除"
