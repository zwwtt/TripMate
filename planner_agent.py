"""DeepSeek 驱动的旅行规划 Agent。"""

import os

import requests
from dotenv import load_dotenv


class TripPlannerAgent:
    """调用 DeepSeek Chat Completions，根据旅行需求生成行程。"""

    API_URL = "https://api.deepseek.com/chat/completions"
    MODEL = "deepseek-flash"

    def __init__(self) -> None:
        load_dotenv(override=True)
        self.api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()

    def plan(self, request: dict, budget_plan: dict | None = None) -> str:
        if not self.api_key or self.api_key == "请替换为你的DeepSeek_API_Key":
            raise ValueError("没有读取到 DeepSeek API Key。请检查项目根目录的 .env 文件。")

        prompt = (
            "请为用户规划一份具体、实用、节奏合理的旅行行程。按天分段，"
            "每天包含上午、下午、晚上安排，并说明推荐理由、餐饮方向和交通衔接。"
            "结合预算、人数组成、偏好和特殊要求；预算不足时明确提醒。"
            "景点信息如不确定，请标注需出行前核实，不要编造票价、开放时间或交通时长。\n\n"
            f"目的地：{request['destination']}\n"
            f"天数：{request['days']} 天\n"
            f"人数：{request['people']} 人\n"
            f"人均预算：{request['budget']} 元\n"
            f"旅行偏好：{request['preference'] or '未指定'}\n"
            f"特殊要求：{request['special'] or '无'}"
        )
        if budget_plan:
            prompt += "\n预算拆分参考（全团）：" + "、".join(
                f"{name}约{amount}元"
                for name, amount in budget_plan["categories"].items()
            )
        try:
            response = requests.post(
                self.API_URL,
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.MODEL,
                    "thinking": {"type": "disabled"},
                    "messages": [
                        {"role": "system", "content": "你是 TripMate 的旅行规划 Agent。请用简体中文回答，结构清晰且信息具体。"},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.7,
                    "max_tokens": 3000,
                },
                timeout=90,
            )
            response.raise_for_status()
            payload = response.json()
            choice = payload["choices"][0]
            content = choice.get("message", {}).get("content")
            if content is None:
                content = ""
            if isinstance(content, str):
                result = content.strip()
            else:
                result = str(content).strip()
            if not result:
                finish_reason = choice.get("finish_reason", "未知")
                usage = payload.get("usage", {})
                raise RuntimeError(
                    "DeepSeek 规划 Agent 返回空正文 "
                    f"(finish_reason={finish_reason}, usage={usage})。"
                    "已关闭思考模式；请检查模型响应或稍后重试。"
                )
            return result
        except requests.Timeout as exc:
            raise RuntimeError("请求 DeepSeek 超时，请稍后重试。") from exc
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 401:
                raise RuntimeError("DeepSeek API Key 无效，请检查 .env 中的密钥。") from exc
            detail = exc.response.text[:500] if exc.response is not None else str(exc)
            raise RuntimeError(f"DeepSeek 接口返回错误：{detail}") from exc
        except requests.RequestException as exc:
            raise RuntimeError(f"无法连接 DeepSeek：{exc}") from exc
