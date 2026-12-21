"""Open-Meteo 城市预报。按目的地当地日期对齐行程。"""
from datetime import date, timedelta
import math
import re

import requests


class WeatherError(Exception):
    pass


def fetch(url, **params):
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict) or data.get("error"):
            raise ValueError
        return data
    except (requests.RequestException, ValueError) as exc:
        raise WeatherError("天气服务暂时不可用，请稍后重试。") from exc


def cities(name):
    name = re.split(r"省|自治区", name.strip())[-1].removesuffix("市")
    if not name:
        return []
    data = fetch("https://geocoding-api.open-meteo.com/v1/search",
                 name=name, count=10, language="zh")
    return [p for p in data.get("results", []) or [] if isinstance(p, dict)
            and p.get("name") and isinstance(p.get("latitude"), (int, float))
            and isinstance(p.get("longitude"), (int, float))]


def label(place):
    return " · ".join(dict.fromkeys(place[k] for k in ("country", "admin1", "admin2", "name")
                                   if place.get(k)))


def describe(code):
    if code in (0, 1, 2, 3):
        return ["晴", "大致晴朗", "多云", "阴"][int(code)]
    if code in (45, 48):
        return "雾"
    if code in (95, 96, 99):
        return "雷暴"
    if code in (71, 73, 75, 77, 85, 86):
        return "雪"
    if code in (56, 57, 66, 67):
        return "冻雨"
    if code in (51, 53, 55, 61, 63, 65, 80, 81, 82):
        return "雨"
    return "暂无"


def advice(sky, rain, high, low, wind, uv):
    tips = []
    if sky in ("雷暴", "冻雨", "雪") or (wind is not None and wind >= 40):
        tips.append("优先室内，避开山顶及水上活动")
    elif sky == "雨" or (rain is not None and rain >= 60):
        tips.append("带雨具，准备室内备选")
    elif sky == "雾":
        tips.append("避开观景台，预留交通时间")
    if high is not None and high >= 32:
        tips.append("避开午后高温，随身带水")
    if low is not None and low <= 10:
        tips.append("带保暖外套")
    if uv is not None and uv >= 6:
        tips.append("带遮阳帽和防晒用品")
    return "；".join(tips) or "出发前复查天气"


FIELDS = ("weather_code", "temperature_2m_min", "temperature_2m_max",
          "precipitation_probability_max", "wind_speed_10m_max", "uv_index_max",
          "sunrise", "sunset")


def forecast(place, start, days):
    data = fetch("https://api.open-meteo.com/v1/forecast",
                 latitude=place["latitude"], longitude=place["longitude"],
                 timezone="auto", forecast_days=16, daily=",".join(FIELDS))
    daily = data.get("daily")
    if not isinstance(daily, dict) or not isinstance(daily.get("time"), list):
        raise WeatherError("天气服务没有返回逐日预报。")
    dates = daily["time"]
    rows = []
    for n in range(days):
        day = (start + timedelta(days=n)).isoformat()
        if day not in dates:
            continue
        i = dates.index(day)

        def value(field):
            seq = daily.get(field)
            v = seq[i] if isinstance(seq, list) and i < len(seq) else None
            if field in ("sunrise", "sunset"):
                return v[11:16] if isinstance(v, str) and len(v) >= 16 else "—"
            return v if isinstance(v, (float, int)) and math.isfinite(v) else None

        code, low, high, rain, wind, uv, rise, setting = map(value, FIELDS)
        if all(v is None for v in (code, low, high, rain, wind)):
            continue
        sky = describe(code)
        rows.append({"天数": n+1, "日期": day, "天气": sky,
                     "最低℃": low, "最高℃": high, "降水概率%": rain,
                     "建议": advice(sky, rain, high, low, wind, uv),
                     "最大风速km/h": wind, "紫外线指数": uv, "日出": rise, "日落": setting})
    return {"城市": label(place), "逐日预报": rows}


def trip_weather(request, place):
    try:
        start = date.fromisoformat(request.get("start_date") or "")
        last = start + timedelta(days=request["days"]-1)
    except (ValueError, OverflowError):
        return None, "请填写有效的出发日期（YYYY-MM-DD），本次未使用天气。"
    if request.get("end_date") and request["end_date"] != last.isoformat():
        return None, "返程日期与旅行天数不一致，按首尾两天都计入行程计算，本次未使用天气。"
    try:
        report = forecast(place, start, request["days"])
    except WeatherError as exc:
        return None, str(exc)
    count = len(report["逐日预报"])
    if not count:
        return None, "旅行日期超出可用预报范围或数据缺失，请在临近出发时重新查询。"
    return report, (f"仅 {count} 天有预报，其余日期未按天气调整。" if count < request["days"] else "")
