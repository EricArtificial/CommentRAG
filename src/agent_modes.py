from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.config import DATA_DIR


@dataclass(frozen=True)
class AgentMode:
    key: str
    label: str
    description: str
    placeholder: str
    welcome: str
    dataset_path: Path
    embeddings_path: Path
    metadata_path: Path
    manifest_path: Path
    prompt_role: str
    output_sections: tuple[str, ...]
    sample_questions: tuple[str, ...]


ANALYSIS_DIR = DATA_DIR / "analysis"

AGENT_MODES: dict[str, AgentMode] = {
    "eldercare_needs": AgentMode(
        key="eldercare_needs",
        label="养老需求",
        description="分析老年人及其子女的养老服务需求",
        placeholder="询问养老需求、照护痛点或服务优先级…",
        welcome="当前为“养老需求”模式。我会从清洗后的养老需求知识库检索证据，归纳需求类别和服务启示。",
        dataset_path=ANALYSIS_DIR / "eldercare_comments_valid.csv",
        embeddings_path=ANALYSIS_DIR / "eldercare_needs_embeddings.npy",
        metadata_path=ANALYSIS_DIR / "eldercare_needs_metadata.jsonl",
        manifest_path=ANALYSIS_DIR / "eldercare_needs_embedding_manifest.json",
        prompt_role="养老需求分析 Agent，负责识别老年人及其子女的需求、困难、服务缺口和优先级",
        output_sections=("直接回答", "需求类别", "服务启示"),
        sample_questions=(
            "哪些养老需求最集中？",
            "老年人本人和子女的需求有什么差异？",
            "数字适老服务的主要痛点是什么？",
            "家庭照护者最需要哪些支持？",
            "社区养老服务应该优先补哪些短板？",
        ),
    ),
    "app_retrofit": AgentMode(
        key="app_retrofit",
        label="小程序改造",
        description="把 APP 评论转化为可执行的小程序改造需求",
        placeholder="询问小程序功能、交互、稳定性或服务流程改造…",
        welcome="当前为“小程序改造”模式。我会从清洗后的 APP 改造评论库检索证据，并转化为问题诊断、改造方案和实施优先级。",
        dataset_path=ANALYSIS_DIR / "app_retrofit_comments_valid.csv",
        embeddings_path=ANALYSIS_DIR / "app_retrofit_embeddings.npy",
        metadata_path=ANALYSIS_DIR / "app_retrofit_metadata.jsonl",
        manifest_path=ANALYSIS_DIR / "app_retrofit_embedding_manifest.json",
        prompt_role="养老服务小程序改造 Agent，负责把用户反馈转化为产品、交互、技术和服务流程改造任务",
        output_sections=("问题诊断", "改造需求", "实施优先级", "验收指标"),
        sample_questions=(
            "小程序最需要优先修复哪些问题？",
            "人脸认证和登录流程应该如何改造？",
            "如何提升老年用户的操作易用性？",
            "订单、客服和投诉流程有哪些短板？",
            "请整理一份小程序改造优先级清单。",
        ),
    ),
}

DEFAULT_AGENT_MODE = "eldercare_needs"


def get_agent_mode(key: str) -> AgentMode:
    return AGENT_MODES.get(key, AGENT_MODES[DEFAULT_AGENT_MODE])
