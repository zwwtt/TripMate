"""从定稿中提取站点，用高德 Web 服务查询相邻站点之间的路线。"""

import math
import os
import time
from functools import lru_cache

import requests
from pathlib import Path
from dotenv import dotenv_values
from travel_config import windows_user_value

from review_agent import QwenAgent, valid_list


MODES = {"驾车": "driving", "步行": "walking", "公交": "transit/integrated"}


class StopExtractor(QwenAgent):
    def extract(self, request, final):
        data = self._ask("路线提取", """
从最终行程按天提取明确出现的、可在地图搜索的地点，按实际游览顺序排列。
格式 {"days":[{"day":1,"city":"大理市","stops":["大理古城","崇圣寺三塔"]}]}。
city 填当地行政城市名，不带省名。只处理目的地市内交通，不含跨城航班或火车。
不补充虚构站点，不使用酒店、午餐等泛称。每一天都要返回，跨城市游览或
无法确定城市时 stops 返回空数组。""",
                         {"目的地": request["destination"], "天数": request["days"], "行程": final})
        days = data.get("days")
        if not isinstance(days, list) or len(days) != request["days"]:
            raise RuntimeError("提取的路线天数与表单不一致。")
        for number, day in enumerate(days, 1):
            if (not isinstance(day, dict) or day.get("day") != number
                    or not isinstance(day.get("city"), str) or not valid_list(day.get("stops"))):
                raise RuntimeError("智谱GLM返回的站点格式不完整。")
        return days


class Amap:
    def __init__(self, key, mode):
        self.key = key
        self.mode = mode
        self.choices = {}
        self.last = 0
        self.stop_reason = ""
        self.locate = lru_cache(maxsize=256)(self._locate)
        self.route = lru_cache(maxsize=256)(self._route)

    def get(self, path, **params):
        if self.stop_reason:
            return {}
        time.sleep(max(0, self.last + 0.55 - time.monotonic()))
        self.last = time.monotonic()
        try:
            response = requests.get("https://restapi.amap.com/v3/" + path,
                                    params=dict(params, key=self.key), timeout=10)
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError
        except (requests.RequestException, ValueError):
            # 请求 URL 含密钥，不能把原始异常展示给用户。
            self.stop_reason = "高德连接失败或响应异常，已暂停后续查询。"
            return {}
        if str(data.get("status")) != "1":
            code = str(data.get("infocode", ""))
            if code.startswith("100") or code.startswith("400"):
                self.stop_reason = f"高德服务错误 {code[:5]}，请检查 Web 服务 Key、权限与配额。"
            return {}
        return data

    def _locate(self, city, name):
        data = self.get("place/text", city=city, citylimit="true", keywords=name, offset=15)
        options = {}
        for poi in data.get("pois") or []:
            point = self._point(poi)
            if point and point[0]:
                area = " ".join(str(poi.get(k) or "") for k in ("adname", "address")).strip()
                options[point] = (area, str(poi.get("type") or ""))
        self.choices[city, name] = [(point, info[0]) for point, info in options.items()]

        return next(iter(options), None)

    @staticmethod
    def _point(poi):
        location = poi.get("location")
        if not isinstance(location, str):
            return None
        try:
            x, y = map(float, location.split(","))
            if -180 <= x <= 180 and -90 <= y <= 90:
                return poi["name"], f"{x:.6f},{y:.6f}"
        except ValueError:
            pass
        return None

    def _route(self, city, origin, destination, mode=None):
        mode = mode or self.mode
        params = {"origin": origin, "destination": destination}
        if mode == "公交":
            params.update(city=city, cityd=city)
        data = self.get("direction/" + MODES[mode], **params)
        field = "transits" if mode == "公交" else "paths"
        try:
            path = data["route"][field][0]
            distance, duration = int(path["distance"]), int(path["duration"])
            if distance >= 0 and duration >= 0:
                return distance, duration
        except (IndexError, KeyError, TypeError, ValueError):
            pass
        return None

    def faster_order(self, city, points, original):
        """固定首尾，用直线距离挑一个少折返候选，再用道路耗时验证。"""
        coords = [tuple(map(float, p[1].split(","))) for p in points]
        scale = math.cos(math.radians(coords[0][1]))

        def length(order):
            return sum(math.hypot((coords[a][0]-coords[b][0])*scale, coords[a][1]-coords[b][1])
                       for a, b in zip(order, order[1:]))

        order = list(range(len(points)))
        candidates = [order[:i] + order[i:j+1][::-1] + order[j+1:]
                      for i in range(1, len(order)-2) for j in range(i+1, len(order)-1)]
        best = min([order] + candidates, key=length)
        if best == order:
            return ""
        total = 0
        for a, b in zip(best, best[1:]):
            leg = self.route(city, points[a][1], points[b][1])
            if not leg:
                return ""
            total += leg[1]
        saved = (original-total)//60
        if saved > 0:
            return " → ".join(points[i][0] for i in best) + f"（预计节省 {saved} 分钟）"
        return ""

    def plan_day(self, day, selected=None, modes=None):
        city = day["city"].strip()
        names = day["stops"]
        rows, meters, seconds, count = [], 0, 0, 0
        points = selected if selected is not None else [
            self.locate(city, n) if city and len(names) >= 2 else None for n in names]
        choices = day.get("choices", {n: self.choices.get((city, n), []) for n in names})
        modes = modes or [self.mode] * (len(points)-1)
        legs = []
        for i, (a, b) in enumerate(zip(points, points[1:])):
            result = None
            row = {"起点": a[0] if a else names[i], "终点": b[0] if b else names[i+1],
                   "距离": "—", "预计用时": "—", "状态": ""}
            if not a or not b:
                row["状态"] = "；".join(n + ("待确认" if choices[n] else "未找到")
                                        for n, pt in zip(names[i:i+2], (a, b)) if not pt)
            if a and b:
                if (day.get("legs") and day["modes"][i] == modes[i]
                        and day["points"][i:i+2] == [a,b] and day["legs"][i]):
                    result = day["legs"][i]
                else:
                    result = self.route(city, a[1], b[1], modes[i])
                row["状态"] = "无可用路线"
                if result:
                    m, s = result
                    meters += m
                    seconds += s
                    count += 1
                    row.update(距离=f"{m/1000:.2f} km", 预计用时=f"{math.ceil(s/60)} 分钟", 状态=modes[i])
            legs.append(result)
            rows.append(row)
        suggestion = ""
        if 4 <= len(points) <= 12 and count == len(rows) and self.mode != "公交" and set(modes) == {self.mode}:
            suggestion = self.faster_order(city, points, seconds)
        return {"day": day["day"], "city": city, "rows": rows, "count": count,
                "modes": modes, "legs": legs, "suggestion": suggestion, "choices": choices, "points": points, "stops": names,
                "km": meters/1000, "minutes": math.ceil(seconds/60)}


def amap_key():
    env_file = Path(__file__).resolve().with_name(".env")
    # 兼容 AMAP_API_KEY（旧版）和 AMAP_KEY（队友迭代版）两种变量名
    key = os.getenv("AMAP_KEY", "").strip() or os.getenv("AMAP_API_KEY", "").strip()
    if not key:
        config = dotenv_values(env_file, encoding="utf-8-sig")
        key = ((config.get("AMAP_KEY") or config.get("AMAP_API_KEY") or "").strip()
               or windows_user_value("AMAP_KEY") or windows_user_value("AMAP_API_KEY"))
    return key


def recalculate(day, mode, selected, modes=None):
    client = Amap(amap_key(), mode)
    updated = client.plan_day(day, selected, modes)
    return updated, client.stop_reason


def plan_routes(request, final, mode):
    key = amap_key()
    if not key:
        return [], "未读取到 AMAP_KEY，请检查环境变量或项目根目录 .env。"
    if not key.isascii() or not key.isalnum():
        return [], "AMAP_KEY 格式异常，请检查是否包含空格、中文引号或其他符号。"
    client = Amap(key, mode)
    results = []
    try:
        for day in StopExtractor().extract(request, final):
            result = client.plan_day(day)
            if client.stop_reason:
                return results, client.stop_reason
            results.append(result)
    except RuntimeError as exc:
        return results, str(exc)
    except (TypeError, ValueError, KeyError, AttributeError):
        return results, "路线数据格式异常，请核对地点后重试。"
    return results, ""

