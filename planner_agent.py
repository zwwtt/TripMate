"""DeepSeek 驱动的旅行规划 Agent。"""

import json
import os
from budget_agent import budget_scope

import requests
from dotenv import load_dotenv


class TripPlannerAgent:
    """调用 DeepSeek Chat Completions，根据旅行需求生成行程。"""

    API_URL = "https://api.deepseek.com/chat/completions"
    MODEL = "deepseek-flash"

    def __init__(self) -> None:
        load_dotenv()
        self.api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
        self.model = os.getenv("DEEPSEEK_MODEL", self.MODEL).strip()

    def plan(self, request: dict, budget_plan: dict | None = None, *,
             requirements=None, previous=None, issues=None) -> str:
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
            f"偏好往返方式：{request.get('round_trip_mode', '未指定')}。据此安排首尾日衔接，自驾考虑停车及休息，不限制市内交通方式。"
            f"预算范围：{budget_scope(request)}，市内交通始终计入。以此范围为准，预算表注明范围。"
            "若包含往返交通费，单列并计入总额，可调整分类比例；无可靠报价时注明预留金额或待核实，不能按零元处理。"
            "若不包含，往返交通费仅在预算表外说明。\n"
            f"全程人均预算：{request['budget']} 元，全团总预算：{request['budget'] * request['people']} 元。初稿和修订均以此为准，忽略与此冲突的审核意见。\n"
            f"旅行偏好：{request['preference'] or '未指定'}\n"
            f"特殊要求：{request['special'] or '无'}"
        )
        prompt += (
            f"\n出发城市：{request.get('origin') or '未指定'}，"
            f"日期：{request.get('start_date') or '未指定'} 至 {request.get('end_date') or '未指定'}。"
            "\n请在行程结尾仅列一次全团预算拆分表，注明人均和全团总额。请附上优化说明，解释路线和预算取舍。以原始表单为准，明确标注冲突或假设。"
        )
        if requirements:
            prompt += "\n需求及参考数据：" + json.dumps(requirements, ensure_ascii=False)
            if "天气" in requirements:
                prompt += (
                    "\n仅使用所附预报，对应当地日期、城市及天数。预报缺失的日期或其他城市不得推测天气。"
                    "雷暴、大风或降水概率≥60%时优先将户外活动与天气合适的日期调换，"
                    "保留固定预约、交通和用户限制；不能调换则提供具体的室内备选。"
                    "高温避开午后户外。按日说明调整原因，结合温度、紫外线及日出日落给出"
                    "穿衣、携带物品和适合拍照的时段，不要把预报当成确定事实。"
                )
        if previous and issues:
            prompt += "\n根据以下意见修订上一版，保留合理安排，输出完整行程并说明调整。"
            prompt += "\n上一版：" + previous + "\n审查意见：" + json.dumps(issues, ensure_ascii=False)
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
                    "model": self.model,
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
