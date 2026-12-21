"""旅行规划工作流：需求分析 → 预算工具 → 规划 Agent → 审查 Agent → 结果评估。"""

from budget_agent import BudgetAgent
from planner_agent import TripPlannerAgent
from review_agent import ItineraryReviewAgent, RequirementAgent
from meituan_agent import MeituanTravelAgent, service_label
from weather_agent import trip_weather


def evaluate_itinerary(request: dict, text: str) -> dict:
    """对模型结果做可复现的完整性检查，不声称验证事实正确性。"""
    checks = {
        "目的地已提及": request["destination"].casefold() in text.casefold(),
        "有逐日安排": any(token in text for token in ("第 1 天", "第1天", "Day 1", "第一天")),
        "包含餐饮建议": any(token in text for token in ("餐", "美食", "早餐", "午餐", "晚餐")),
        "包含交通建议": any(token in text for token in ("交通", "地铁", "公交", "打车", "步行")),
        "包含优化说明": "优化说明" in text or "调整" in text,
    }
    passed = sum(checks.values())
    return {"checks": checks, "score": round(passed / len(checks) * 100),
            "passed": passed, "total": len(checks)}


def run_trip_workflow(request: dict, search_meituan: bool = False, weather_place=None, *,
                      previous=None, feedback=(), progress=None) -> dict:
    """编排 Agent 和工具，保留各阶段输出供 UI 展示和评价。"""
    report = progress or (lambda stage: None)
    report("正在计算全团预算")
    budget = BudgetAgent().estimate(request)  # 本地工具调用
    if feedback:
        request = {**request, "历次修改要求（按时间先后）": list(feedback)}
    report("智谱GLM正在提取需求")
    requirements = RequirementAgent().analyze(request)
    if feedback:
        requirements["用户修改要求"] = list(feedback)
        requirements["修改规则"] = "最新要求优先于旧偏好，保留未涉及的安排。目的地、日期、人数、天数和预算以表单为准。"
    weather, weather_warning = None, ""
    if weather_place:
        report("正在获取天气预报")
        weather, weather_warning = trip_weather(request, weather_place)
        requirements["天气"] = weather or {"逐日预报": []}
    planner = TripPlannerAgent()
    reviewer = ItineraryReviewAgent()
    report("DeepSeek 正在修改上一版" if feedback else "DeepSeek 正在生成初稿")
    draft = planner.plan(request, budget, requirements=requirements,
                         previous=previous, issues=list(feedback[-1:]))
    final = draft
    reviews = []
    handoff = ["智谱GLM提取需求及本地预算估算 → DeepSeek 生成初稿"]
    if feedback:
        handoff[0] = "上一版行程及历次用户反馈 → 智谱GLM分析 → DeepSeek 修改"
    if weather:
        handoff.insert(0, "Open-Meteo 逐日预报 → DeepSeek 规划与智谱GLM审查")
    max_revisions = 2
    for index in range(max_revisions + 1):
        report(f"智谱GLM正在进行第 {index + 1} 轮审核")
        issues = reviewer.review(request, budget, final, requirements)
        reviews.append(issues)
        handoff.append(f"智谱GLM第 {index + 1} 次审查，提出 {len(issues)} 条意见")
        if not issues or index == max_revisions:
            break
        report(f"DeepSeek 正在进行第 {index + 1} 次修订")
        final = planner.plan(request, budget, requirements=requirements,
                             previous=final, issues=issues)
        handoff.append(f"DeepSeek 第 {index + 1} 次修订")
    report("正在检查行程完整性")
    evaluation = evaluate_itinerary(request, final)
    meituan_result = None
    meituan_error = None
    if search_meituan:
        try:
            report("正在查询美团" + service_label(request))
            meituan_result = MeituanTravelAgent().search(request, final)
        except Exception as error:
            meituan_error = f"{type(error).__name__}: {error}"
    return {"budget": budget, "draft": draft, "final": final,
            "evaluation": evaluation,
            "weather": weather, "weather_warning": weather_warning,
            "meituan_result": meituan_result, "meituan_error": meituan_error,
            "requirements": requirements, "reviews": reviews,
            "handoff": handoff + ["最终行程 → 本地完整性检查"]}
