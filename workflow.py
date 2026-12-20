"""旅行规划工作流：预算工具 → 规划 Agent → 审查 Agent → 结果评估。"""

from budget_agent import BudgetAgent
from planner_agent import TripPlannerAgent
from review_agent import ItineraryReviewAgent
from review_agent_openai import ItineraryReviewAgentOpenAI
from meituan_agent import MeituanTravelAgent
from amap_agent import AmapRouteAgent


def run_review(request: dict, budget: dict, draft: str) -> tuple[str, str]:
    """用第二个大模型审查；失败时自动降级回 DeepSeek，保证流程不中断。"""
    try:
        return ItineraryReviewAgentOpenAI().review(request, budget, draft), "第二个大模型"
    except Exception:
        return ItineraryReviewAgent().review(request, budget, draft), "DeepSeek（降级）"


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


def run_trip_workflow(request: dict, search_meituan: bool = False,
                      search_route: bool = False) -> dict:
    """编排 Agent 和工具，保留各阶段输出供 UI 展示和评价。"""
    budget = BudgetAgent().estimate(request)  # 本地工具调用
    draft = TripPlannerAgent().plan(request, budget)
    final, review_model = run_review(request, budget, draft)
    evaluation = evaluate_itinerary(request, final)
    meituan_result = None
    meituan_error = None
    if search_meituan:
        try:
            meituan_result = MeituanTravelAgent().search(request)
        except Exception as error:
            meituan_error = f"{type(error).__name__}: {error}"
    route_result = None
    route_error = None
    if search_route:
        try:
            route_result = AmapRouteAgent().search(request)
        except Exception as error:
            route_error = f"{type(error).__name__}: {error}"
    handoff = ["预算估算 → 规划 Agent", f"规划初稿 → 审查 Agent（{review_model}）", "优化结果 → 评价器"]
    if search_route:
        handoff.append("高德地图 Agent → 路线查询工具调用")
    if search_meituan:
        handoff.append("美团旅行 Agent → 机酒价格工具调用")
    return {"budget": budget, "draft": draft, "final": final,
            "evaluation": evaluation, "review_model": review_model,
            "meituan_result": meituan_result, "meituan_error": meituan_error,
            "route_result": route_result, "route_error": route_error,
            "handoff": handoff}
