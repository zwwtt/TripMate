"""Presentation helpers for a single TripMate session."""
import math
from budget_agent import budget_scope
from meituan_agent import service_label
from html import escape
import pydeck as pdk
import streamlit as st
import streamlit.components.v1 as components


from markdown_it import MarkdownIt


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f1f5f4;color:#203c44;font:16px/1.8 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:930px;margin:auto;padding:32px 18px;overflow-wrap:anywhere}
header,article{padding:clamp(18px,4vw,40px);border-radius:20px;margin-bottom:18px}
header{background:linear-gradient(120deg,#103e51,#167972);color:white}
header b{font-size:13px;letter-spacing:3px;color:#c9f1dd}
header h1{font-size:clamp(28px,6vw,46px);line-height:1.25;margin:20px 0 10px}
aside{display:flex;gap:10px;flex-wrap:wrap;margin-top:20px}
aside span{background:#ffffff1c;border:1px solid #ffffff47;border-radius:12px;padding:6px 14px}
article{background:white;border:1px solid #dae6e3}
h2,h3,h4,article h1{color:#12645e;line-height:1.45;break-after:avoid}
article h1,article h2{font-size:21px}article>h2:first-child{margin:0 0 20px;padding-left:12px;border-left:4px solid #da9452}
p{margin:8px 0}a{color:#0d6b74}ul,ol{padding-left:24px}
table{border-collapse:collapse;width:100%;font-size:14px;margin:16px 0}
th,td{text-align:left;padding:9px;border-bottom:1px solid #dae6e3}
th{background:#e2f1ed;color:#155d58}tr:nth-child(even){background:#f7faf9}
tr,li{break-inside:avoid}pre{white-space:pre-wrap}footer{text-align:center;color:#527174;font-size:13px}
@media(max-width:580px){th,td{padding:4px}table{font-size:12px}main{padding:10px}}
@media print{body{background:white;font-size:11pt}main{padding:0}header,article{border-radius:0;padding:12px}
header,header b{background:white;color:#104958}aside span{padding:0 12px 0 0}thead{display:table-header-group}}
"""


def mode_label(mode):
    return "公共交通（含地铁）" if mode == "公交" else mode


def export_html(request, result, version):
    md = MarkdownIt("commonmark", {"html": False, "breaks": True}).enable("table").disable("image")
    title = escape(request["destination"]) + f' · {request["days"]} 天旅行计划'
    dates = " — ".join(escape(request[k]) for k in ("start_date", "end_date") if request.get(k))
    overview = [f'{request["people"]} 人同行', f'人均 ¥{request["budget"]:,}', f'全团 ¥{result["budget"]["total"]:,}']
    overview.append("往返：" + escape(request.get("round_trip_mode", "未指定")))
    overview.append(budget_scope(request))
    sections = []
    def add(title, body):
        sections.append(f"<article><h2>{escape(title)}</h2>{body}</article>")

    details = "".join(f"<p><strong>{label}</strong>　{escape(request[key])}</p>"
                      for key, label in [("origin", "出发地"), ("preference", "偏好"), ("special", "特别安排")]
                      if request.get(key))
    if details:
        add("旅行需求", details)
    add("每日行程", md.render(result["final"]))
    if result["reviews"][-1]:
        add("出发前待确认", "".join(f"<p>{escape(issue)}</p>" for issue in result["reviews"][-1]))
    if result.get("weather"):
        add("天气参考 · Open-Meteo", "".join("<p>" + " · ".join(
            escape(f"{k} {v}") for k,v in row.items()) + "</p>" for row in result["weather"]["逐日预报"]))
    for day in result.get("routes", ([], ""))[0]:
        fields = ["起点", "终点", "距离", "预计用时", "状态"]
        rows = "".join("<tr>" + "".join(f"<td>{escape(mode_label(r[k]) if k == "状态" else r[k])}</td>" for k in fields)
                       + "</tr>" for r in day["rows"])
        add(f'第 {day["day"]} 天 · {day["city"]}交通',
            "<table><thead><tr>" + "".join(f"<th>{k}</th>" for k in fields)
            + "</tr></thead><tbody>" + rows + "</tbody></table>")
    if result.get("meituan_result"):
        add("美团 · " + service_label(request), md.render(result["meituan_result"]))
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · 第 {version} 版</title><style>{STYLE}</style></head>
<body><main><header><b>TRIPMATE　 /　 第 {version} 版</b><h1>{title}</h1>{dates}
<aside>{''.join(f"<span>{x}</span>" for x in overview)}</aside></header>
{''.join(sections)}<footer>TripMate　·　出发前请核实开放时间、交通和实时价格</footer>
</main></body></html>"""


def close_warning():
    st.warning("关闭或刷新网页后，当前行程和对话可能丢失，请及时导出。")
    components.html("""
    <script>
    try {
      const warn = e => { e.preventDefault(); e.returnValue = true; };
      window.parent.addEventListener('beforeunload', warn);
      window.addEventListener('pagehide', () => window.parent.removeEventListener('beforeunload', warn));
    } catch (_) {}
    </script>""", height=0)


def route_map(day):
    stops = [{"xy": list(map(float, point[1].split(","))), "name": point[0], "n": str(i)}
             if point else None for i, point in enumerate(day["points"], 1)]
    dots = [s for s in stops if s]
    if not dots:
        return
    lines = [{"a": a["xy"], "b": b["xy"], "name": a["name"] + " → " + b["name"]}
             for a, b in zip(stops, stops[1:]) if a and b]
    xs, ys = zip(*(s["xy"] for s in dots))
    span = max(max(xs)-min(xs), 2*(max(ys)-min(ys)), .018)
    view = pdk.ViewState(longitude=(max(xs)+min(xs))/2, latitude=(max(ys)+min(ys))/2,
                         zoom=max(1, math.log2(200/span)))
    layers = [
        pdk.Layer("LineLayer", lines, get_source_position="a", get_target_position="b",
                  get_color=[20, 116, 129], get_width=4),
        pdk.Layer("ScatterplotLayer", dots, get_position="xy", get_fill_color=[13, 91, 109],
                  radius_min_pixels=15, radius_max_pixels=15, pickable=True),
        pdk.Layer("TextLayer", dots, get_position="xy", get_text="n", get_size=16,
                  get_color=[255, 255, 255], pickable=True)]
    st.pydeck_chart(pdk.Deck(layers=layers, initial_view_state=view, map_style="light",
                             tooltip={"text": "{name}"}))
    st.caption(" → ".join(f'{s["n"]}. {s["name"]}' if s else "待确认" for s in stops))
    st.caption("连线表示游览顺序，不代表道路轨迹。高德坐标与底图可能有偏移，导航请以高德为准。")


def move_version(delta):
    trip = st.session_state.trip
    source, target = ("history", "future") if delta < 0 else ("future", "history")
    comment, snapshot = trip[source].pop()
    trip[target].append((comment, trip["result"]))
    trip["result"] = snapshot
