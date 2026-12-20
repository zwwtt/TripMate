"""调用美团酒旅开放接口查询酒旅信息。

Token 只从本地 .env 读取，不写入仓库。
注：官方 CLI 的 axios 请求与当前接口存在兼容问题（返回 400），
这里改用 requests 直接调用同一接口，已实测可返回真实数据。
"""

import os

import requests
from dotenv import load_dotenv

API_URL = "https://mcp-open-cater.meituan.com/v1/api/voyage/openapi/query"


class MeituanTravelAgent:
    """通过美团酒旅开放接口查询酒店、机票、火车票、景点与行程。"""

    def __init__(self, api_key: str | None = None) -> None:
        load_dotenv(override=True)
        self.token = (api_key or os.getenv("MEITUAN_TRAVEL_TOKEN", "")).strip()

    def search(self, request: dict) -> str:
        if not self.token:
            raise ValueError("未读取到 MEITUAN_TRAVEL_TOKEN，请检查项目根目录 .env。")

        origin = request.get("origin", "")
        destination = request["destination"]
        start_date = request.get("start_date", "未指定")
        end_date = request.get("end_date", "未指定")
        query = (
            f"查询从{origin or '出发地未指定'}到{destination}的机票，"
            f"出发日期{start_date}，返程日期{end_date}；"
            f"并查询{destination}同期酒店价格，{request['people']}位出行者。"
            "请返回真实可查的价格和对应来源链接；不提供的信息请明确说明。"
        )

        try:
            response = requests.post(
                API_URL,
                headers={"Authorization": self.token, "Content-Type": "application/json"},
                json={"city": destination, "query": query},
                timeout=120,
            )
            response.raise_for_status()
        except requests.Timeout as exc:
            raise RuntimeError("美团酒旅查询超时，请稍后重试。") from exc
        except requests.RequestException as exc:
            raise RuntimeError(f"无法连接美团接口：{exc}") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError("美团接口返回的不是有效 JSON。") from exc

        # 接口成功标志：result == SUCCESS
        if str(payload.get("result", "")).upper() != "SUCCESS":
            msg = payload.get("msg") or payload.get("data") or "未知错误"
            raise RuntimeError(f"美团酒旅查询失败：{str(msg)[:500]}")

        data = str(payload.get("data", "")).strip()
        if not data:
            raise RuntimeError("美团接口运行成功，但没有返回结果。")

        # 清理可能的 XML 标签并去掉末尾的提示尾巴
        data = data.replace("<answer>", "").replace("</answer>", "").strip()
        return data
