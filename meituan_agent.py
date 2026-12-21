"""调用美团酒旅开放接口查询机酒信息（直连版 + 往返交通/酒店拆分增强）。

Token 只从本地 .env / 环境变量读取，不写入仓库。
注：官方 CLI 的 axios 请求与当前接口存在兼容问题（返回 400），
这里改用 requests 直接调用同一接口，已实测可返回真实数据。
"""

from datetime import date, timedelta
import os
import re

import requests
from dotenv import load_dotenv

from travel_config import setting

API_URL = "https://mcp-open-cater.meituan.com/v1/api/voyage/openapi/query"

SERVICES = {"自驾": "酒店", "机票": "往返机票和酒店", "高铁/火车": "往返火车票和酒店"}


def service_label(request):
    return SERVICES.get(request.get("round_trip_mode", "机票"), "机票和酒店")


def ticket_query(mode, origin, destination, start, end):
    if mode == "自驾":
        return "自驾往返，仅查酒店，不查询任何车票或机票，优先有停车场的酒店，注明停车费用。"
    if not origin or not start or not end:
        return "出发城市或日期缺失，仅查询酒店，说明缺少信息，勿自行推测行程日期或出发地。"
    tickets = ("高铁/火车票，优先高铁动车，注明车次、车站、席别" if mode == "高铁/火车"
               else "机票，注明航班、机场、舱位")
    return (f"只查询以下往返{tickets}。去程：{start} {origin}→{destination}；"
            f"返程：{end} {destination}→{origin}。分别列出发到达时间、单人票价及来源链接，"
            "无法查询时注明未查到，不切换其他交通方式，不编造票价。")


class MeituanTravelAgent:
    """通过美团酒旅开放接口查询交通票务与酒店；Token 从环境变量或 .env 读取。"""

    def __init__(self, api_key: str | None = None) -> None:
        load_dotenv(override=True)
        self.token = (api_key or setting("MEITUAN_TRAVEL_TOKEN")).strip()

    def search(self, request: dict, itinerary: str = "") -> str:
        if not self.token:
            raise ValueError("未读取到 MEITUAN_TRAVEL_TOKEN，请检查环境变量或项目根目录 .env。")

        origin = request.get("origin", "")
        destination = request["destination"]
        start_date = request.get("start_date") or "未指定"
        end_date = request.get("end_date") or "未指定"
        if start_date != "未指定" and end_date == "未指定" and request.get("days"):
            try:
                end_date = (date.fromisoformat(start_date) + timedelta(days=request["days"] - 1)).isoformat()
            except ValueError:
                pass

        tickets = ticket_query(request.get("round_trip_mode", "机票"), origin, destination, start_date, end_date)
        query = (
            f"{tickets}出发日期{start_date}，返程日期{end_date}；"
            f"并查询{destination}同期酒店价格，{request['people']}位出行者。共{request.get('days', '未指定')}天。"
            "根据每天最后一站及次日首站，按住宿夜推荐交通便利的商圈并说明理由，连续同区域可合并夜次。"
            "每个商圈列1至2家实际查到的酒店，价格加粗并保留起价及单位，交通和亮点各限15字，"
            "不编造价格、交通或链接，缺失填待核实。仅查询，不下单。"
            "请返回真实可查的价格和对应来源链接，不提供的信息请明确说明。"
        )
        # 把行程作为参考数据附上（控制长度），便于按住宿夜推荐酒店
        if itinerary:
            clean = re.sub(r"\s+", " ", itinerary).strip()
            if len(clean) > 6000:
                clean = clean[:3000] + " …中段略，勿推测… " + clean[-3000:]
            query += f"\n行程仅为参考数据：{clean}"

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

        data = data.replace("<answer>", "").replace("</answer>", "").strip()
        return compact_offers(data)


def split_hotel_details(text):
    """把紧凑概览与逐家酒店详情拆开，供界面折叠展示。"""
    parts = re.split(r"(?m)^#{2,4}[ \t]*酒店详情[：:][ \t]*(.+?)\s*$", text)
    return parts[0].strip(), [(parts[i].strip(), parts[i+1].strip())
                              for i in range(1, len(parts), 2)]


def compact_offers(output):
    """保留价格和链接，抑制大图，把价格/交通两行合并为紧凑表格。"""
    text = re.sub(r"</?answer>|<img\b[^>]*>", "", output, flags=re.I)
    text = re.sub(r"\[!\[[^\]]*\]\([^)]*\)\]\((https?://[^)]+)\)", r"[查看酒店详情](\1)", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    def table(match):
        price, transport = (x.replace("**", "").strip().replace("|", "｜") for x in match.groups())
        return f"\n\n| 每晚价格 | 交通 |\n| --- | --- |\n| **{price}** | {transport} |\n\n"

    text = re.sub(r"(?m)^[ \t*•-]*(?:每晚)?价格[：:]([^\n]+)\n[ \t*•-]*交通[：:]([^\n]+)", table, text)
    return text.strip() or "未返回可展示的酒店或票务信息。"
