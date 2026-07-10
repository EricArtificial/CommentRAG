from __future__ import annotations

import argparse
import os
import re
from pathlib import Path

import pandas as pd


os.environ.setdefault("MPLCONFIGDIR", "/tmp/final-market-matplotlib")


DEMAND_CATEGORIES: dict[str, list[str]] = {
    "政策办理与信息咨询": [
        "申请", "办理", "流程", "手续", "资格", "条件", "政策", "咨询", "怎么申领",
        "如何申领", "证明", "材料", "待遇", "优待证", "老年卡", "养老保险", "养老金",
        "退休", "社保", "低保", "补贴", "津贴", "消费券",
    ],
    "数字适老与线上服务": [
        "人脸识别", "识别", "认证", "验证", "登录", "登陆", "注册", "验证码", "闪退", "卡顿", "打不开",
        "无法使用", "不能用", "不支持", "不会用", "操作", "界面", "字体", "更新",
        "系统", "app", "小程序", "线上", "老年模式", "适老版", "密码", "url",
        "苹果手机", "摄像头", "下载", "广告", "bug", "灵敏",
    ],
    "医疗健康与陪诊": [
        "看病", "就医", "医院", "医生", "医疗", "医保", "药", "慢性病", "康复",
        "健康管理", "体检", "陪诊", "挂号", "护理", "失能", "失智", "认知症",
        "卧床", "残疾", "疾病",
    ],
    "经济保障与费用负担": [
        "费用", "收费", "价格", "负担", "没钱", "困难", "贫困", "救助", "报销",
        "低保", "养老金", "养老保险", "补贴", "津贴", "消费券", "优惠", "免费",
        "工资", "退款", "扣费",
    ],
    "居家照料与生活协助": [
        "居家养老", "上门", "家政", "保姆", "护工", "照护", "照料", "生活不能自理",
        "做饭", "买菜", "助洁", "助浴", "助行", "助急", "日常生活", "家庭养老床位",
        "送餐", "助餐", "洗澡", "陪护",
    ],
    "专业护理与长期照护": [
        "长期护理", "长护险", "专业护理", "护理员", "失能照护", "失智照护",
        "失能", "失智", "医养结合", "康复护理", "照护等级", "能力评估", "喘息服务", "日间照料",
        "托养", "护理床",
    ],
    "养老机构与社区服务": [
        "养老院", "敬老院", "养老机构", "福利院", "社区养老", "日间照料中心",
        "养老服务中心", "入住", "床位", "机构养老", "社区服务", "老年大学",
        "老年活动", "助老餐厅",
    ],
    "助餐与营养": [
        "助餐", "送餐", "老年餐", "助老餐厅", "食堂", "餐食", "营养", "吃饭",
        "做饭", "配餐",
    ],
    "适老化改造与居家安全": [
        "适老化改造", "无障碍", "扶手", "防滑", "摔倒", "跌倒", "居家安全",
        "紧急呼叫", "报警", "轮椅", "辅具", "电梯", "楼梯", "卫生间改造",
    ],
    "精神慰藉与社会参与": [
        "孤独", "陪伴", "聊天", "精神慰藉", "心理", "老年大学", "文化活动",
        "娱乐", "社交", "探访", "关爱", "空巢", "独居",
    ],
    "出行与行动支持": [
        "出行", "交通", "公交", "乘车", "老年卡", "优待卡", "助行", "接送",
        "轮椅", "行动不便", "电梯", "上下楼",
    ],
    "服务质量与消费保障": [
        "服务态度", "服务质量", "投诉", "退款", "欺骗", "诈骗", "乱收费", "售后",
        "客服", "预约", "迟到", "爽约", "不专业", "安全", "隐私", "监管",
        "评价", "价格不透明", "合同", "违约", "忽悠", "骗老年人", "保洁", "打扫",
        "强迫下载",
    ],
    "家庭照护者支持": [
        "子女", "儿女", "儿子", "女儿", "父母", "爸妈", "爸爸", "妈妈", "爷爷",
        "奶奶", "外公", "外婆", "照顾老人", "照护压力", "没时间照顾", "喘息服务",
        "家庭照护者", "家属",
    ],
}

EXPLICIT_ELDERCARE_TERMS = [
    "老人", "老年人", "高龄", "养老", "退休", "养老金", "敬老院", "养老院",
    "居家养老", "机构养老", "社区养老", "长期护理", "长护险", "失能", "失智",
    "适老化", "助老", "老年卡", "优待卡", "老年大学", "独居", "空巢",
    "爷爷", "奶奶", "外公", "外婆", "父母", "爸妈", "家里老人", "照顾老人",
    "高龄津贴", "老年津贴", "养老服务", "家庭养老床位",
]

ELDERCARE_TOPIC_TERMS = [
    "养老", "长护险", "老来健康", "陪诊", "老年", "退休", "社保", "医保",
    "人社", "残疾", "照护", "护理", "安心养老",
]

ELDER_RELATED_TOPIC_TERMS = [
    "养老", "老年", "老人", "高龄", "长护险", "照护", "陪诊", "老来健康",
    "适老", "助老", "敬老",
]

APP_RETROFIT_CATEGORIES: dict[str, list[str]] = {
    "登录注册与账号": [
        "登录", "登陆", "注册", "验证码", "密码", "账号", "账户", "收不到短信",
        "无法进入", "进不去",
    ],
    "身份认证与人脸识别": [
        "认证", "人脸识别", "实名认证", "身份证", "识别", "验证", "摄像头", "拍照",
    ],
    "性能稳定与响应速度": [
        "闪退", "卡顿", "崩溃", "打不开", "打开太慢", "加载", "白屏", "黑屏",
        "错误", "异常", "超时", "网络", "服务器", "bug", "死机",
    ],
    "系统兼容与版本更新": [
        "更新", "版本", "苹果", "ios", "安卓", "华为", "不兼容", "不支持",
        "url", "升级", "下载地址",
    ],
    "适老化交互与易用性": [
        "老人", "老年人", "字体", "界面", "操作复杂", "太复杂", "繁琐", "看不懂",
        "不会用", "适老", "语音", "步骤", "找不到", "不方便", "难用",
    ],
    "业务功能与信息查询": [
        "办理", "查询", "证明", "社保", "医保", "退休", "养老金", "功能", "记录",
        "数据", "信息", "政策", "业务", "申请", "下载证明",
    ],
    "定位签到与现场作业": [
        "定位", "签到", "打卡", "信标", "蓝牙", "服务计划", "服务端", "范围",
    ],
    "广告与内容治理": [
        "广告", "色情", "弹窗", "内容", "资讯", "诱导", "误点",
    ],
    "隐私保护与营销骚扰": [
        "隐私", "骚扰电话", "电话骚扰", "卖了", "手机号", "泄露", "强制实名",
        "强制下载", "拍照上传", "营销",
    ],
    "客服售后与投诉处理": [
        "客服", "售后", "投诉", "态度", "回复", "沟通", "解决", "没人管",
        "处理", "工单",
    ],
    "预约订单与履约体验": [
        "预约", "订单", "下单", "取消", "迟到", "爽约", "接单", "派单", "时间",
        "上门", "履约",
    ],
    "价格收费与退款": [
        "价格", "收费", "费用", "退款", "扣费", "优惠券", "会员", "充值", "提现",
        "违约金", "加价",
    ],
    "服务人员质量与安全": [
        "阿姨", "保洁", "保姆", "护工", "陪诊师", "服务人员", "不专业", "偷",
        "安全", "健康", "传染", "资质", "打扫", "照顾",
    ],
    "正向体验与功能验证": [
        "方便", "好用", "快捷", "满意", "专业", "耐心", "靠谱", "及时", "省心",
        "清晰", "实用", "顺利", "贴心",
    ],
}

SERVICE_SIGNAL_TERMS = [
    "需要", "希望", "建议", "应该", "能否", "可否", "如何", "怎么", "办理", "申请",
    "咨询", "困难", "问题", "无法", "不能", "失败", "不便", "麻烦", "收费", "费用",
    "服务", "帮助", "照顾", "改善", "提供", "支持", "投诉", "预约", "退款",
]

LOW_VALUE_EXACT = {
    "好", "很好", "不错", "可以", "好用", "非常好", "挺好的", "满意", "支持",
    "垃圾", "太差", "差评", "不好用", "无语", "呵呵", "一般", "还行", "赞",
    "五星好评", "非常满意", "很好用", "骗人的", "辣鸡",
}

GENERIC_SPAM_PATTERNS = [
    re.compile(r"^[\W_]*(好评|支持|点赞|加油|感谢|谢谢)[\W_！!。,.，]*$"),
    re.compile(r"^[\W_]*(垃圾|辣鸡|差评|不好用|太差|无语)[\W_！!。,.，]*$"),
    re.compile(r"^[\d\W_]+$"),
]

NEGATIVE_TERMS = [
    "失败", "不能", "无法", "不好", "太差", "垃圾", "投诉", "欺骗", "诈骗", "乱收费",
    "卡顿", "闪退", "崩溃", "失望", "不合理", "麻烦", "困难", "不方便", "拒绝",
    "迟到", "爽约", "不专业", "没人管", "没用", "坑人", "扣费",
]

POSITIVE_TERMS = [
    "满意", "方便", "好用", "感谢", "谢谢", "耐心", "及时", "专业", "不错",
    "关怀", "贴心", "解决", "顺利", "清楚", "便捷", "实用", "靠谱",
]

FAMILY_TERMS = [
    "我爸", "我妈", "父亲", "母亲", "爸妈", "父母", "爷爷", "奶奶", "外公", "外婆",
    "家里老人", "我家老人", "我老伴", "老人家", "岳父", "岳母", "公公", "婆婆",
    "照顾老人", "家属",
]

OLDER_SELF_PATTERNS = [
    re.compile(r"我.{0,8}(?:岁|退休|养老金|老年证|优待卡)"),
    re.compile(r"本人.{0,12}(?:岁|退休|养老金|老年人|老人)"),
    re.compile(r"我们老年人|我们老人|老年人自己"),
]

PROFESSIONAL_PATTERNS = [
    re.compile(r"我是.{0,12}(?:养老机构|护理员|社区工作|民政|服务机构|从业人员)"),
    re.compile(r"我们(?:养老机构|机构|社区|单位)"),
    re.compile(r"我(?:打算|准备|计划).{0,10}(?:开设|开办|运营).{0,8}养老机构"),
]


def contains_any(text: str, terms: list[str]) -> bool:
    lowered = text.lower()
    return any(term.lower() in lowered for term in terms)


def normalize_text(value: object) -> str:
    text = "" if pd.isna(value) else str(value)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"\[[A-Z_]+\]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def extract_request_text(text: str, source_type: str) -> str:
    if source_type == "app_review":
        return text
    parts = re.split(r"\s*(?:答复：|回复情况：|回复：|答复内容：)", text, maxsplit=1)
    request = parts[0].strip()
    return request or text


def classify_audience(text: str) -> str:
    if contains_any(text, FAMILY_TERMS):
        return "子女/家庭照护者"
    if any(pattern.search(text) for pattern in OLDER_SELF_PATTERNS):
        return "老年人本人"
    if any(pattern.search(text) for pattern in PROFESSIONAL_PATTERNS):
        return "服务人员/机构"
    if "你的身份：本人" in text and contains_any(text, ["退休", "养老金", "老年卡", "优待卡"]):
        return "老年人本人"
    return "公众/身份不明"


def classify_sentiment(text: str, rating: str) -> str:
    try:
        score = float(rating)
    except (TypeError, ValueError):
        score = None
    if score is not None:
        if score <= 2:
            return "负向"
        if score >= 4:
            return "正向"
    neg = sum(text.count(term) for term in NEGATIVE_TERMS)
    pos = sum(text.count(term) for term in POSITIVE_TERMS)
    if neg > pos:
        return "负向"
    if pos > neg:
        return "正向"
    return "中性/信息型"


def classify_demands(text: str) -> list[str]:
    labels = [
        category
        for category, terms in DEMAND_CATEGORIES.items()
        if contains_any(text, terms)
    ]
    return labels


def is_elder_related_topic(topic: str) -> bool:
    return contains_any(topic, ELDER_RELATED_TOPIC_TERMS)


def classify_app_retrofit(text: str) -> list[str]:
    return [
        category
        for category, terms in APP_RETROFIT_CATEGORIES.items()
        if contains_any(text, terms)
    ]


def assess_app_retrofit_value(text: str, labels: list[str]) -> tuple[str, str]:
    compact = re.sub(r"[\W_]+", "", text)
    if len(compact) < 8:
        return "剔除", "文本过短，无法形成改造任务"
    if compact.lower() in LOW_VALUE_EXACT or any(pattern.match(text) for pattern in GENERIC_SPAM_PATTERNS):
        return "剔除", "仅含笼统评价或情绪表达"
    if not labels:
        return "剔除", "未识别出具体功能、体验或服务改造线索"
    if len(compact) >= 18 or len(labels) >= 2:
        return "核心有效", "可转化为明确的产品或服务改造任务"
    return "补充有效", "包含单一但可识别的改造线索"


def assess_value(row: pd.Series, text: str, demands: list[str]) -> tuple[str, str, int]:
    topic = str(row.get("topic", ""))
    source_type = str(row.get("source_type", ""))
    compact = re.sub(r"[\W_]+", "", text)
    explicit = contains_any(text, EXPLICIT_ELDERCARE_TERMS)
    topic_prior = contains_any(topic, ELDERCARE_TOPIC_TERMS)
    service_signal = contains_any(text, SERVICE_SIGNAL_TERMS)

    relevance_score = 0
    relevance_score += 3 if explicit else 0
    relevance_score += 1 if topic_prior else 0
    relevance_score += 1 if service_signal else 0
    relevance_score += 1 if demands else 0

    if len(compact) < 6:
        return "剔除", "文本过短", relevance_score
    if compact.lower() in LOW_VALUE_EXACT or any(pattern.match(text) for pattern in GENERIC_SPAM_PATTERNS):
        return "剔除", "仅含笼统评价或情绪表达", relevance_score
    if not explicit and not topic_prior:
        return "剔除", "与老年养老或养老服务缺乏明确关联", relevance_score
    if source_type == "app_review" and not explicit and not service_signal:
        return "剔除", "养老相关应用中的泛化评价，缺少具体需求", relevance_score
    if source_type == "app_review" and len(compact) < 12 and not demands:
        return "剔除", "信息量不足，无法识别具体需求", relevance_score
    if not demands:
        return "剔除", "未表达可识别的具体养老需求或服务问题", relevance_score
    if relevance_score >= 5 and (len(compact) >= 18 or source_type != "app_review"):
        return "核心有效", "养老相关且包含明确需求或服务问题", relevance_score
    return "补充有效", "养老相关但需求信息较简略", relevance_score


def apply_elder_topic_override(
    row: pd.Series,
    status: str,
    reason: str,
    demands: list[str],
) -> tuple[str, str, list[str]]:
    topic = str(row.get("topic", ""))
    if not is_elder_related_topic(topic):
        return status, reason, demands
    if not demands and row.get("source_type", "") == "app_review":
        demands = ["数字适老与线上服务"]
    elif not demands:
        demands = ["政策办理与信息咨询"]
    if status == "剔除":
        return "补充有效", "养老/老人相关 topic 按研究口径直接纳入", demands
    return status, reason, demands


def explode_demands(df: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for _, row in df.iterrows():
        labels = [label for label in row["demand_labels"].split("|") if label]
        for label in labels:
            rows.append(
                {
                    "item_id": row["item_id"],
                    "audience": row["audience"],
                    "demand_category": label,
                    "sentiment": row["sentiment"],
                }
            )
    return pd.DataFrame(rows)


def pct(count: int, denominator: int) -> str:
    return f"{count / denominator * 100:.1f}%" if denominator else "0.0%"


def save_barh(series: pd.Series, title: str, xlabel: str, output: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    if series.empty:
        return
    fig, ax = plt.subplots(figsize=(8.2, max(4.5, len(series) * 0.42)))
    colors = ["#4472C4" if i % 2 == 0 else "#8FAADC" for i in range(len(series))]
    series.sort_values().plot.barh(ax=ax, color=colors, edgecolor="#333333", linewidth=0.4)
    ax.set_title(title, fontsize=13)
    ax.set_xlabel(xlabel)
    ax.set_ylabel("")
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    fig.tight_layout()
    fig.savefig(output.with_suffix(".pdf"), bbox_inches="tight")
    fig.savefig(output.with_suffix(".png"), dpi=180, bbox_inches="tight")
    plt.close(fig)


def configure_chinese_font() -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams["font.sans-serif"] = [
        "PingFang SC", "Songti SC", "Hiragino Sans GB", "Arial Unicode MS", "DejaVu Sans"
    ]
    plt.rcParams["axes.unicode_minus"] = False


def build_report(
    raw: pd.DataFrame,
    analyzed: pd.DataFrame,
    valid: pd.DataFrame,
    demand_long: pd.DataFrame,
    report_path: Path,
    figures_dir: Path,
) -> None:
    n_raw = len(raw)
    n_valid = len(valid)
    core_n = int((analyzed["value_status"] == "核心有效").sum())
    supplement_n = int((analyzed["value_status"] == "补充有效").sum())
    excluded_n = int((analyzed["value_status"] == "剔除").sum())
    recovered_n = int(
        (
            (analyzed["initial_value_status"] == "剔除")
            & (analyzed["value_status"] != "剔除")
        ).sum()
    )

    exclusion = analyzed.loc[analyzed["value_status"] == "剔除", "exclusion_reason"].value_counts()
    audiences = valid["audience"].value_counts()
    sentiments = valid["sentiment"].value_counts()
    demand_counts = demand_long["demand_category"].value_counts()
    demand_by_audience = pd.crosstab(demand_long["demand_category"], demand_long["audience"])
    source_types = valid["source_type"].value_counts()

    date_values = pd.to_datetime(valid["date"], errors="coerce", utc=True)
    date_min = date_values.min()
    date_max = date_values.max()
    date_range = "日期缺失较多，不能可靠界定"
    if pd.notna(date_min) and pd.notna(date_max):
        date_range = f"{date_min.date().isoformat()} 至 {date_max.date().isoformat()}"

    lines = [
        "# 老年人及其子女养老服务需求：评论数据清洗与统计分析报告",
        "",
        "## 摘要",
        "",
        (
            f"研究以 {n_raw:,} 条中文公开评论、政务咨询、留言与问答记录为初始样本，"
            f"围绕老年人养老需求以及子女/家庭照护者对养老服务的需求开展文本分析。"
            f"经相关性、信息量和重复性规则筛选，保留 {n_valid:,} 条有效记录"
            f"（{pct(n_valid, n_raw)}），其中核心有效 {core_n:,} 条、补充有效 {supplement_n:,} 条；"
            f"剔除 {excluded_n:,} 条无价值或研究范围外记录。"
        ),
        (
            "有效文本采用可复现的规则词典进行多标签需求分类，并识别诉求主体与情绪倾向。"
            "结果用于描述公开网络文本中被主动表达的需求，不代表老年人口总体比例，也不作因果推断。"
        ),
        "",
        "## 一、研究目标与分析口径",
        "",
        "研究目标包括：",
        "",
        "1. 识别老年人在经济保障、健康照护、日常生活、数字服务、机构与社区服务等方面的养老需求。",
        "2. 区分老年人本人、子女/家庭照护者、服务人员/机构及身份不明公众表达的服务诉求。",
        "3. 清除与养老无关、信息量不足、仅含情绪或笼统评价的记录，形成可审计的有效样本。",
        "4. 统计不同需求主题、诉求主体、来源类型和情绪倾向的分布，为服务设计和后续调研提供线索。",
        "",
        f"有效样本中可解析日期范围为 {date_range}。分析单位为一条文本记录；一条文本可同时属于多个需求类别，因此需求主题百分比之和可能超过 100%。",
        "",
        "## 二、数据来源与清洗方法",
        "",
        (
            "原始数据包含应用商店评价、政府公开咨询、政府公开留言、12345 公开案例和民政 FAQ。"
            "清洗依次执行文本规范化、提问/诉求段提取、养老相关性判断、信息价值判断和需求可识别性判断。"
        ),
        "",
        "剔除规则包括：",
        "",
        "- 文本过短，无法形成完整语义；",
        "- 仅含“好用”“垃圾”“支持”等笼统评价或单纯情绪；",
        "- 与老年、养老、退休、长期护理、适老化或家庭照护缺乏明确关联；",
        "- 虽来自养老相关应用，但没有具体需求、问题或服务体验；",
        "- 无法识别任何需求主题或服务信号。",
        "",
        "按照扩展研究口径，topic 明确涉及养老、老年、老人、长护险、照护、陪诊、适老或助老的记录全部纳入 valid 数据集。即使文本较短或仅表达总体体验，也作为补充有效样本保留。第一轮被排除的 APP 评论另行进入养老服务 APP 改造分析，不与总体养老需求频率混为一谈。",
        f"按该规则从第一轮 excluded 中回收 {recovered_n:,} 条记录。",
        "",
        "表 1　样本清洗结果",
        "",
        "| 样本状态 | 记录数 | 占初始样本 |",
        "|---|---:|---:|",
        f"| 核心有效 | {core_n:,} | {pct(core_n, n_raw)} |",
        f"| 补充有效 | {supplement_n:,} | {pct(supplement_n, n_raw)} |",
        f"| 剔除 | {excluded_n:,} | {pct(excluded_n, n_raw)} |",
        f"| 合计 | {n_raw:,} | 100.0% |",
        "",
        "表 2　剔除原因",
        "",
        "| 剔除原因 | 记录数 | 占剔除样本 |",
        "|---|---:|---:|",
    ]
    lines.extend(
        f"| {reason} | {count:,} | {pct(int(count), excluded_n)} |"
        for reason, count in exclusion.items()
    )
    lines.extend(
        [
            "",
            "## 三、有效样本描述",
            "",
            "表 3　有效样本来源类型",
            "",
            "| 来源类型 | 记录数 | 占有效样本 |",
            "|---|---:|---:|",
        ]
    )
    lines.extend(
        f"| {name} | {count:,} | {pct(int(count), n_valid)} |"
        for name, count in source_types.items()
    )
    lines.extend(
        [
            "",
            "表 4　诉求主体分布",
            "",
            "| 诉求主体 | 记录数 | 占有效样本 |",
            "|---|---:|---:|",
        ]
    )
    lines.extend(
        f"| {name} | {count:,} | {pct(int(count), n_valid)} |"
        for name, count in audiences.items()
    )
    lines.extend(
        [
            "",
            "自动主体识别依赖文本中的自称和亲属称谓。未出现明确身份线索的政务问答与应用评价归入“公众/身份不明”，不应被解释为老年人本人样本。",
            "",
            f"![图 1　有效文本的诉求主体]({figures_dir.name}/audience_distribution.png)",
            "",
            "图 1 注：主体依据提问或诉求段中的自称、年龄和亲属称谓识别；无法可靠识别者归入“公众/身份不明”。",
            "",
            "## 四、养老服务需求主题",
            "",
            "表 5　需求主题分布（多标签）",
            "",
            "| 排名 | 需求主题 | 涉及记录数 | 占有效样本 |",
            "|---:|---|---:|---:|",
        ]
    )
    lines.extend(
        f"| {rank} | {name} | {count:,} | {pct(int(count), n_valid)} |"
        for rank, (name, count) in enumerate(demand_counts.items(), start=1)
    )

    lines.extend(
        [
            "",
            f"![图 2　有效文本中的养老服务需求主题]({figures_dir.name}/demand_categories.png)",
            "",
            "图 2 注：同一文本可匹配多个需求主题；横轴为涉及该主题的有效记录数。分类基于预设中文关键词词典，样本量为有效记录数。",
            "",
            "表 6　老年人本人和子女/家庭照护者的需求比较",
            "",
            "| 需求主题 | 老年人本人记录数 | 组内占比 | 子女/家庭照护者记录数 | 组内占比 |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    older_n = int(audiences.get("老年人本人", 0))
    family_n = int(audiences.get("子女/家庭照护者", 0))
    for category in demand_counts.index:
        older = int(demand_by_audience.get("老年人本人", pd.Series(dtype=int)).get(category, 0))
        family = int(demand_by_audience.get("子女/家庭照护者", pd.Series(dtype=int)).get(category, 0))
        lines.append(
            f"| {category} | {older:,} | {pct(older, older_n)} | {family:,} | {pct(family, family_n)} |"
        )

    lines.extend(
        [
            "",
            "该比较反映文本中明确可识别主体的绝对频次。由于大量记录缺少年龄和身份信息，不能据此推断两类人群的总体需求强弱。",
            "",
            "## 五、情绪与服务痛点",
            "",
            "表 7　情绪倾向分布",
            "",
            "| 情绪倾向 | 记录数 | 占有效样本 |",
            "|---|---:|---:|",
        ]
    )
    lines.extend(
        f"| {name} | {count:,} | {pct(int(count), n_valid)} |"
        for name, count in sentiments.items()
    )

    negative_demands = (
        demand_long.loc[demand_long["sentiment"] == "负向", "demand_category"]
        .value_counts()
        .head(6)
    )
    lines.extend(
        [
            "",
            "负向文本集中涉及以下主题：" + "、".join(
                f"{name}（{count:,} 条）" for name, count in negative_demands.items()
            ) + "。负向比例受应用商店评价样本结构影响，不能直接等同于养老服务满意度。",
            "",
            "## 六、主要发现",
            "",
        ]
    )

    top_findings = list(demand_counts.head(5).items())
    for idx, (name, count) in enumerate(top_findings, start=1):
        lines.append(
            f"{idx}. **{name}**是高频主题之一，涉及 {count:,} 条记录（占有效样本 {pct(int(count), n_valid)}）。"
        )

    lines.extend(
        [
            "",
            "需求主题之间存在明显交叉。例如，线上资格认证失败同时涉及数字适老、政策办理和服务可及性；失能老人入住机构的咨询同时涉及专业护理、经济负担和家庭照护者支持。服务设计应围绕完整使用场景组合供给，而非仅按单一部门事项拆分。",
            "",
            "## 七、政策与服务建议",
            "",
            "1. 建立线上与线下并行的养老服务入口，为人脸识别失败、不会使用智能手机和材料准备困难的老年人提供人工兜底。",
            "2. 将补贴资格、申请条件、办理材料、服务目录和进度查询整合为一次告知，减少重复咨询与跨部门往返。",
            "3. 对失能、独居、高龄和经济困难老人开展主动识别与需求评估，衔接居家照料、助餐、助医、康复护理和机构床位。",
            "4. 将子女和家庭照护者纳入服务对象，增加喘息服务、短期托养、照护培训、远程信息反馈和紧急替代照护。",
            "5. 完善上门服务人员资质、价格透明、预约履约、投诉退款和安全追溯机制，降低家庭购买服务的不确定性。",
            "6. 后续问卷和访谈应对网络文本中较少被观察到的精神慰藉、社会参与、临终照护和农村服务可及性进行主动追问。",
            "",
            "## 八、局限性",
            "",
            "- 样本来自公开网络与政务互动，不是概率抽样，年轻网民和负向体验可能被过度代表。",
            "- 应用商店评价占比较高，数字服务问题的频率可能高于线下真实需求占比。",
            "- 主体、情绪和需求类别由规则词典自动识别，存在漏判、误判和语境歧义。",
            "- 政务文本优先截取“答复/回复”之前的提问或诉求段；少数格式异常文本可能无法完全分离答复内容。",
            "- 公开文本无法稳定获得年龄、性别、城乡、收入、失能等级和家庭结构，不能开展可靠的人群异质性推断。",
            "",
            "## 九、复现说明",
            "",
            "逐条分析结果保存在 `data/analysis/eldercare_comments_analyzed.csv`；有效样本保存在 `data/analysis/eldercare_comments_valid.csv`；最终剔除样本及原因保存在 `data/analysis/eldercare_comments_excluded.csv`。第一轮 excluded 中 APP 评论的独立改造样本保存在 `data/analysis/app_retrofit_comments_valid.csv`。运行 `python3 scripts/analyze_eldercare_needs.py` 可重新生成全部表格、图形和报告。",
        ]
    )
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_app_retrofit_report(
    candidates: pd.DataFrame,
    valuable: pd.DataFrame,
    excluded: pd.DataFrame,
    report_path: Path,
    figures_dir: Path,
) -> None:
    category_counts = (
        valuable["app_retrofit_labels"].str.get_dummies("|").sum().sort_values(ascending=False)
    )
    topic_counts = valuable["topic"].value_counts()
    core_n = int((valuable["app_retrofit_status"] == "核心有效").sum())
    supplement_n = int((valuable["app_retrofit_status"] == "补充有效").sum())
    lines = [
        "# 养老服务 APP 改造：用户评论清洗与需求报告",
        "",
        "## 一、样本与清洗结果",
        "",
        (
            f"报告对主分析第一轮判定为 excluded 的 {len(candidates):,} 条 APP 评论进行独立清洗。"
            f"其中保留 {len(valuable):,} 条可用于养老服务 APP 改造的评论"
            f"（{pct(len(valuable), len(candidates))}），包括核心有效 {core_n:,} 条、"
            f"补充有效 {supplement_n:,} 条；再次剔除 {len(excluded):,} 条。"
        ),
        "",
        "APP 改造样本强调评论能否转化为功能、交互、稳定性、服务流程或运营治理任务。"
        "因此，部分不适合用于总体养老需求统计的评论，仍可作为产品改造证据保留。",
        "",
        "表 1　APP 改造评论清洗结果",
        "",
        "| 状态 | 记录数 | 占候选评论 |",
        "|---|---:|---:|",
        f"| 核心有效 | {core_n:,} | {pct(core_n, len(candidates))} |",
        f"| 补充有效 | {supplement_n:,} | {pct(supplement_n, len(candidates))} |",
        f"| 剔除 | {len(excluded):,} | {pct(len(excluded), len(candidates))} |",
        "",
        "## 二、APP 改造主题",
        "",
        "表 2　可转化的改造主题（多标签）",
        "",
        "| 排名 | 改造主题 | 涉及评论数 | 占有效 APP 评论 |",
        "|---:|---|---:|---:|",
    ]
    lines.extend(
        f"| {rank} | {name} | {int(count):,} | {pct(int(count), len(valuable))} |"
        for rank, (name, count) in enumerate(category_counts.items(), start=1)
    )
    lines.extend(
        [
            "",
            f"![图 1　养老服务 APP 改造主题]({figures_dir.name}/app_retrofit_categories.png)",
            "",
            "图 1 注：同一评论可以对应多个改造主题；横轴为涉及该主题的有效评论数。",
            "",
            "## 三、评论来源",
            "",
            "表 3　有效 APP 改造评论的 topic 分布",
            "",
            "| Topic | 记录数 | 占有效 APP 评论 |",
            "|---|---:|---:|",
        ]
    )
    lines.extend(
        f"| {name} | {int(count):,} | {pct(int(count), len(valuable))} |"
        for name, count in topic_counts.items()
    )
    lines.extend(
        [
            "",
            "## 四、改造优先级",
            "",
            "1. 优先解决无法登录、人脸认证失败、验证码异常、闪退、卡顿和版本兼容问题；这些问题会直接阻断老年用户完成业务。",
            "2. 建立适老化交互规范，包括大字号、高对比度、语音提示、减少步骤、错误原因说明和可见的人工帮助入口。",
            "3. 对定位、签到、打卡、信标和现场服务计划建立弱网容错、失败重试与人工补录机制。",
            "4. 对预约、订单、派单、取消、退款和投诉建立全流程状态追踪，明确责任方、处理时限和申诉入口。",
            "5. 限制广告弹窗和诱导跳转，强化隐私授权、手机号使用说明和营销退订机制。",
            "6. 将服务人员资质、健康、安全、履约评价与投诉记录纳入可视化档案，降低家庭选择服务人员的风险。",
            "",
            "## 五、输出文件",
            "",
            "- `data/analysis/app_retrofit_comments_valid.csv`：可用于养老服务 APP 改造的有效评论。",
            "- `data/analysis/app_retrofit_comments_excluded.csv`：再次剔除的 APP 评论及原因。",
            "- `data/analysis/app_retrofit_labels_long.csv`：APP 改造主题长表。",
        ]
    )
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean and analyze eldercare-needs comment data.")
    parser.add_argument("--input", type=Path, default=Path("data/eldercare_comments.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/analysis"))
    parser.add_argument("--report", type=Path, default=Path("docs/养老需求评论数据统计报告.md"))
    parser.add_argument("--figures-dir", type=Path, default=Path("docs/figures"))
    args = parser.parse_args()

    raw = pd.read_csv(args.input, dtype=str, keep_default_na=False)
    analyzed = raw.copy()
    analyzed["clean_text"] = analyzed["text"].map(normalize_text)
    analyzed["analysis_text"] = analyzed.apply(
        lambda row: extract_request_text(row["clean_text"], row.get("source_type", "")),
        axis=1,
    )

    demand_values: list[str] = []
    audiences: list[str] = []
    sentiments: list[str] = []
    initial_statuses: list[str] = []
    initial_reasons: list[str] = []
    statuses: list[str] = []
    selection_reasons: list[str] = []
    reasons: list[str] = []
    scores: list[int] = []

    for _, row in analyzed.iterrows():
        text = row["analysis_text"]
        demands = classify_demands(text)
        status, reason, score = assess_value(row, text, demands)
        initial_statuses.append(status)
        initial_reasons.append(reason if status == "剔除" else "")
        status, reason, demands = apply_elder_topic_override(row, status, reason, demands)
        demand_values.append("|".join(demands))
        audiences.append(classify_audience(text))
        sentiments.append(classify_sentiment(text, row.get("rating", "")))
        statuses.append(status)
        selection_reasons.append(reason)
        reasons.append("" if status != "剔除" else reason)
        scores.append(score)

    analyzed["initial_value_status"] = initial_statuses
    analyzed["initial_exclusion_reason"] = initial_reasons
    analyzed["value_status"] = statuses
    analyzed["selection_reason"] = selection_reasons
    analyzed["exclusion_reason"] = reasons
    analyzed["relevance_score"] = scores
    analyzed["audience"] = audiences
    analyzed["sentiment"] = sentiments
    analyzed["demand_labels"] = demand_values
    analyzed["demand_count"] = analyzed["demand_labels"].map(
        lambda value: len([label for label in value.split("|") if label])
    )

    valid = analyzed.loc[analyzed["value_status"] != "剔除"].copy()
    excluded = analyzed.loc[analyzed["value_status"] == "剔除"].copy()
    demand_long = explode_demands(valid)

    app_candidates = analyzed.loc[
        (analyzed["source_type"] == "app_review")
        & (analyzed["initial_value_status"] == "剔除")
    ].copy()
    app_labels: list[str] = []
    app_statuses: list[str] = []
    app_reasons: list[str] = []
    app_selection_reasons: list[str] = []
    for _, row in app_candidates.iterrows():
        labels = classify_app_retrofit(row["clean_text"])
        status, reason = assess_app_retrofit_value(row["clean_text"], labels)
        app_labels.append("|".join(labels))
        app_statuses.append(status)
        app_selection_reasons.append(reason)
        app_reasons.append("" if status != "剔除" else reason)
    app_candidates["app_retrofit_labels"] = app_labels
    app_candidates["app_retrofit_status"] = app_statuses
    app_candidates["app_retrofit_selection_reason"] = app_selection_reasons
    app_candidates["app_retrofit_exclusion_reason"] = app_reasons
    app_valid = app_candidates.loc[app_candidates["app_retrofit_status"] != "剔除"].copy()
    app_excluded = app_candidates.loc[app_candidates["app_retrofit_status"] == "剔除"].copy()
    app_long = (
        app_valid[["item_id", "topic", "sentiment", "app_retrofit_labels"]]
        .assign(app_retrofit_category=lambda frame: frame["app_retrofit_labels"].str.split("|"))
        .explode("app_retrofit_category")
        .drop(columns=["app_retrofit_labels"])
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.figures_dir.mkdir(parents=True, exist_ok=True)

    analyzed.to_csv(args.output_dir / "eldercare_comments_analyzed.csv", index=False)
    valid.to_csv(args.output_dir / "eldercare_comments_valid.csv", index=False)
    excluded.to_csv(args.output_dir / "eldercare_comments_excluded.csv", index=False)
    demand_long.to_csv(args.output_dir / "eldercare_demand_labels_long.csv", index=False)
    app_candidates.to_csv(args.output_dir / "app_retrofit_comments_analyzed.csv", index=False)
    app_valid.to_csv(args.output_dir / "app_retrofit_comments_valid.csv", index=False)
    app_excluded.to_csv(args.output_dir / "app_retrofit_comments_excluded.csv", index=False)
    app_long.to_csv(args.output_dir / "app_retrofit_labels_long.csv", index=False)

    configure_chinese_font()
    save_barh(
        demand_long["demand_category"].value_counts(),
        "有效文本中的养老服务需求主题",
        "涉及记录数（多标签）",
        args.figures_dir / "demand_categories",
    )
    save_barh(
        valid["audience"].value_counts(),
        "有效文本的诉求主体",
        "记录数",
        args.figures_dir / "audience_distribution",
    )
    save_barh(
        app_long["app_retrofit_category"].value_counts(),
        "养老服务 APP 改造主题",
        "涉及评论数（多标签）",
        args.figures_dir / "app_retrofit_categories",
    )

    build_report(raw, analyzed, valid, demand_long, args.report, args.figures_dir)
    build_app_retrofit_report(
        app_candidates,
        app_valid,
        app_excluded,
        Path("docs/养老服务APP改造评论分析报告.md"),
        args.figures_dir,
    )

    print(f"raw_rows={len(raw)}")
    print(f"valid_rows={len(valid)}")
    print(f"excluded_rows={len(excluded)}")
    print(f"app_retrofit_valid_rows={len(app_valid)}")
    print(f"report={args.report}")


if __name__ == "__main__":
    main()
