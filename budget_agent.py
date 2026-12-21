"""按固定比例拆分旅行预算的本地预算 Agent。"""


def budget_scope(request):
    scope = "含" if request.get("include_round_trip") else "不含"
    costs = {"自驾": "燃油或充电费及过路费", "机票": "机票费用", "高铁/火车": "高铁或火车票费用"}
    return scope + "往返" + costs.get(request.get("round_trip_mode"), "机票、高铁及火车票费用")


class BudgetAgent:
    """将人均预算换算为团队预算及分类参考额度。"""

    CATEGORIES = {"住宿": 0.30, "交通": 0.20, "餐饮": 0.25, "门票与体验": 0.15, "机动备用": 0.10}

    def estimate(self, request: dict) -> dict:
        per_person = request["budget"]
        total = per_person * request["people"]
        categories = {name: round(total * share) for name, share in self.CATEGORIES.items()}
        transport = "市内及往返交通" if request.get("include_round_trip") else "市内交通"
        categories[transport] = categories.pop("交通")
        return {
            "per_person": per_person,
            "total": total,
            "per_day": round(per_person / request["days"]),
            "categories": categories,
        }
