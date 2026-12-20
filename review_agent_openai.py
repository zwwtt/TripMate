"""通用的 OpenAI 兼容格式审查 Agent。

支持智谱 GLM、通义千问、Kimi、OpenAI 等任何兼容 OpenAI Chat Completions 的接口。
具体用哪个模型由 .env 中的 REVIEW_BASE_URL / REVIEW_MODEL / REVIEW_API_KEY 决定。
"""

import os

import requests
from dotenv import load_dotenv

from planner_agent import TripPlannerAgent


class ItineraryReviewAgentOpenAI:
    """复核预算、节奏和用户要求，用第二个大模型输出优化后的行程。"""

    def __init__(self) -> None:
        load_dotenv(override=True)
        self.api_key = os.getenv("REVIEW_API_KEY", "").strip()
        self.base_url = os.getenv("REVIEW_BASE_URL", "https://open.bigmodel.cn/api/paas/v4").strip().rstrip("/")
        self.model = os.getenv("REVIEW_MODEL", "glm-4-flash").strip()

    def review(self, request: dict, budget_plan: dict, draft: str) -> str:
        if not self.api_key:
            raise ValueError(
                "未读取到 REVIEW_API_KEY，请在 .env 中配置第二个大模型的密钥。"
            )

        prompt = (
            "你是 TripMate 的行程审查与优化 Agent。请先检查初稿是否符合天数、"
            "人均预算、出行人数、偏好和特殊要求，再直接输出优化后的完整行程。"
            "减少折返，避免每天安排过满，保留休息时间；餐饮和交通建议要具体可执行。"
            "不要声称未核实的票价、营业时间或交通时长是事实。用简体中文，"
            "最后附上'优化说明'，列出你调整的重点。\n\n"
            f"用户需求：{request}\n"
            f"预算拆分：{budget_plan}\n"
            f"规划 Agent 初稿：\n{draft}"
        )

        url = f"{self.base_url}/chat/completions"
        try:
            response = requests.post(
                url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": [
                        {
                            "role": "system",
                            "content": "你是严谨的旅行行程审查 Agent。只基于给定需求和初稿进行优化。",
                        },
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.4,
                    "max_tokens": 3500,
                },
                timeout=120,
            )
            response.raise_for_status()
        except requests.Timeout as exc:
            raise RuntimeError("第二个大模型请求超时，请稍后重试。") from exc
        except requests.RequestException as exc:
            raise RuntimeError(f"无法连接第二个大模型：{exc}") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError("第二个大模型返回的不是有效 JSON。") from exc

        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"第二个大模型返回格式异常：{str(payload)[:300]}") from exc

        result = str(content or "").strip()
        if not result:
            raise RuntimeError("第二个大模型返回了空内容，请稍后重试。")
        return result
