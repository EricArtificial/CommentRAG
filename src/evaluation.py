from __future__ import annotations

TEST_QUESTIONS = [
    "哪些居家养老需求最集中？",
    "独居老人最需要哪些安全和应急支持？",
    "家庭照护者的主要负担是什么？",
    "社区养老服务应该优先补哪些短板？",
    "费用、补贴和医保相关需求体现在哪里？",
]


def retrieval_coverage_summary(results_by_question: dict[str, list[dict]]) -> list[dict]:
    summary: list[dict] = []
    for question, results in results_by_question.items():
        summary.append(
            {
                "question": question,
                "result_count": len(results),
                "top_score": results[0]["score"] if results else None,
                "top_source": results[0].get("source") if results else None,
                "top_topic": results[0].get("topic") if results else None,
            }
        )
    return summary
