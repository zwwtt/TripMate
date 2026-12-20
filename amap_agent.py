"""高德地图 Web 服务 Agent：地理编码 + 路径规划，输出中文交通建议。"""

import os

import requests
from dotenv import load_dotenv

AMAP_BASE = "https://restapi.amap.com/v3"


class AmapRouteAgent:
    """通过高德开放平台 Web 服务 API 查询真实路线数据。

    Token 只从本地 .env 的 AMAP_API_KEY 读取，不写入仓库。
    """

    # 路径规划方式 -> (接口路径, 说明)
    MODES = {
        "driving": ("/direction/driving", "驾车"),
        "walking": ("/direction/walking", "步行"),
        "transit": ("/direction/transit/integrated", "公交/地铁"),
    }

    def __init__(self, api_key: str | None = None) -> None:
        load_dotenv(override=True)
        self.api_key = (api_key or os.getenv("AMAP_API_KEY", "")).strip()

    def _require_key(self) -> None:
        if not self.api_key:
            raise ValueError("未读取到 AMAP_API_KEY，请检查项目根目录 .env 文件。")

    def _get(self, path: str, params: dict) -> dict:
        """调用高德接口并做统一错误检查。"""
        self._require_key()
        payload = {"key": self.api_key, "output": "json"}
        payload.update(params)
        try:
            response = requests.get(AMAP_BASE + path, params=payload, timeout=30)
            response.raise_for_status()
        except requests.Timeout as exc:
            raise RuntimeError("高德接口请求超时，请稍后重试。") from exc
        except requests.RequestException as exc:
            raise RuntimeError(f"无法连接高德接口：{exc}") from exc

        try:
            data = response.json()
        except ValueError as exc:
            raise RuntimeError("高德接口返回的不是有效 JSON。") from exc

        if str(data.get("status")) != "1":
            info = data.get("info", "未知错误")
            raise RuntimeError(f"高德接口返回错误：{info}")
        return data

    def geocode(self, address: str, city: str = "") -> dict:
        """把地址文字转成经纬度。返回 {"location": "经度,纬度", "formatted": 标准地址}。"""
        params = {"address": address}
        if city:
            params["city"] = city
        data = self._get("/geocode/geo", params)
        geocodes = data.get("geocodes") or []
        if not geocodes:
            raise RuntimeError(f"高德没有找到地址“{address}”，请检查地名是否准确。")
        first = geocodes[0]
        return {
            "location": first.get("location", ""),
            "formatted": first.get("formatted_address", address),
        }

    def query_route(self, origin: str, destination: str, mode: str = "driving",
                    city: str = "") -> str:
        """查询两点之间的路线，返回中文可读的多行说明。"""
        if mode not in self.MODES:
            raise ValueError(f"不支持的交通方式：{mode}，可选：{', '.join(self.MODES)}")

        path, mode_name = self.MODES[mode]
        start = self.geocode(origin, city)
        end = self.geocode(destination, city)
        if not start["location"] or not end["location"]:
            raise RuntimeError("起点或终点的坐标解析失败，无法规划路线。")

        params = {
            "origin": start["location"],
            "destination": end["location"],
        }
        if mode == "transit" and city:
            params["city"] = city
        data = self._get(path, params)

        lines = [
            f"**{mode_name}路线：{start['formatted']} → {end['formatted']}**",
            "",
        ]

        if mode in ("driving", "walking"):
            paths = (data.get("route") or {}).get("paths") or []
            if not paths:
                raise RuntimeError("高德没有返回可用的路线。")
            best = paths[0]
            distance_km = round(int(best.get("distance", 0)) / 1000, 1)
            minutes = round(int(best.get("duration", 0)) / 60)
            tolls = best.get("tolls", "0")
            lines.append(f"- 全程约 **{distance_km} 公里**，预计 **{minutes} 分钟**")
            if mode == "driving" and tolls and tolls != "0":
                lines.append(f"- 过路费约 **{tolls} 元**（仅供参考）")
            steps = best.get("steps") or []
            if steps:
                lines.append("- 主要路段：")
                for step in steps[:5]:
                    instruction = step.get("instruction", "").strip()
                    if instruction:
                        lines.append(f"  - {instruction}")
        else:  # transit
            transits = (data.get("route") or {}).get("transits") or []
            if not transits:
                raise RuntimeError("高德没有返回可用的公交/地铁路线。")
            best = transits[0]
            distance_km = round(int(best.get("distance", 0)) / 1000, 1)
            minutes = round(int(best.get("duration", 0)) / 60)
            cost = best.get("cost", "")
            lines.append(f"- 全程约 **{distance_km} 公里**，预计 **{minutes} 分钟**")
            if cost:
                lines.append(f"- 参考票价约 **{cost} 元**")
            for segment in best.get("segments") or []:
                buslines = (segment.get("bus") or {}).get("buslines") or []
                for line in buslines[:2]:
                    name = line.get("name", "")
                    if name:
                        lines.append(f"- 乘坐：**{name}**")

        lines.append("")
        lines.append("> 数据来源：高德地图 Web 服务 API，实际路线与耗时以出行时为准。")
        return "\n".join(lines)

    def search(self, request: dict) -> str:
        """工作流集成入口：根据需求查询出发地到目的地的路线。"""
        destination = request.get("destination", "").strip()
        origin = request.get("origin", "").strip()
        if not destination:
            raise ValueError("需求里没有目的地，无法查询路线。")
        if not origin:
            # 没填出发城市时，查目的地市内一条示意路线（目的地 -> 目的地本身无意义）
            raise ValueError("未填写出发城市，请填写“出发城市”后再查询路线。")

        parts = [f"### 🚗 高德路线查询（{origin} → {destination}）", ""]
        errors = []
        for mode in ("driving", "transit", "walking"):
            try:
                parts.append(self.query_route(origin, destination, mode=mode, city=""))
                parts.append("")
            except Exception as error:  # 单一方式失败不影响其他方式
                errors.append(f"{self.MODES[mode][1]}：{type(error).__name__}: {error}")
        if errors:
            parts.append("⚠️ 部分交通方式查询失败：")
            for item in errors:
                parts.append(f"- {item}")
        return "\n".join(parts).strip()
