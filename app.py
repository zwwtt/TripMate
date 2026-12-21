import streamlit as st
from budget_agent import budget_scope
from meituan_agent import split_hotel_details, SERVICES, service_label
from trip_view import mode_label, close_warning, export_html, move_version, route_map
from amap_agent import MODES, plan_routes, recalculate
from workflow import run_trip_workflow
from weather_agent import WeatherError, cities, label

st.set_page_config(page_title="TripMate｜AI 智能旅行规划助手", page_icon="✈️", layout="wide")

st.markdown("""
<style>
.stApp { background: linear-gradient(135deg, #f5f8ff 0%, #f8fbf8 55%, #fffaf2 100%); }
.block-container { max-width: 1100px; padding-top: 2.5rem; }
.hero { padding: 2.2rem 2.5rem; border-radius: 24px; color: white; background: linear-gradient(115deg,#174c62,#287b79 65%,#55a88d); margin-bottom: 1.4rem; }
.hero h1 { color: white; font-size: 2.4rem; margin: .25rem 0; }
.hero p { color: #e2f4ef; font-size: 1.05rem; margin-bottom: 0; }
.card { background: white; border: 1px solid #e8edf0; border-radius: 18px; padding: 1.2rem 1.4rem; }
</style>
<div class="hero"><div>✈️ &nbsp;把期待，交给一场好旅程</div><h1>TripMate｜AI 智能旅行规划助手</h1><p>告诉我们你想去哪里，和谁同行，以及心中的旅行节奏。</p></div>
""", unsafe_allow_html=True)

@st.fragment
def weather_controls(destination):
    weather_place = None
    if st.checkbox("结合天气预报自动调整行程", key="use_weather"):
        st.caption("请填写出发日期。Open-Meteo 最多提供含今天在内的 16 天预报，一次选一个城市。")
        query = st.text_input("天气查询城市（可单独填写城市名或英文名）",
                              key="weather_city", placeholder="留空使用旅行目的地").strip() or destination.strip()
        if query:
            try:
                options = st.cache_data(ttl=3600, show_spinner=False)(cities)(query)
                if options:
                    weather_place = st.selectbox("请核对天气预报地点", options,
                                                 format_func=lambda p: f"{label(p)} ({p['latitude']:.2f}, {p['longitude']:.2f})")
                else:
                    st.warning("没有匹配城市，可尝试英文名。继续生成将跳过天气。")
            except WeatherError as error:
                st.warning(f"{error} 继续生成将跳过天气。")
    st.session_state.selected_weather = weather_place


st.markdown("### 🧭 你的旅行灵感")
st.caption("填写几项简单信息，先整理好你的旅行需求。")
with st.container(border=True):
    c1, c2 = st.columns([2, 1])
    destination = c1.text_input("旅行目的地", key="trip_destination", placeholder="例如：云南大理")
    c_origin, c_start, c_end = st.columns(3)
    origin = c_origin.text_input("出发城市（查询往返票时填写）", key="trip_origin", placeholder="例如：上海")
    start_date = c_start.date_input("出发日期", key="trip_start", value=None, format="YYYY-MM-DD")
    end_date = c_end.date_input("返程日期", key="trip_end", value=None, format="YYYY-MM-DD")
    date_error = ""
    if start_date and end_date:
        days = (end_date - start_date).days + 1
        if days < 1:
            date_error = "返程日期不能早于出发日期。"
        elif days > 60:
            date_error = "行程最多支持 60 天，请缩短日期范围。"
        c2.metric("旅行天数（含出发和返程当天）", "—" if date_error else f"{days} 天")
    else:
        days = c2.number_input("旅行天数", key="trip_days", min_value=1, max_value=60, value=3, step=1,
                               help="选好出发和返程日期后自动计算。")
        if end_date:
            date_error = "已选择返程日期，请补充出发日期。"
    if date_error:
        st.warning(date_error)
    round_trip_mode = st.radio("偏好往返方式", list(SERVICES), index=1, horizontal=True,
                               key="trip_round_trip_mode")
    c3, c4 = st.columns(2)
    people = c3.number_input("出行人数", key="trip_people", min_value=1, max_value=50, value=2, step=1)
    budget = c4.number_input("人均预算（元）", key="trip_budget", min_value=0, value=5000, step=500)
    cost_label = ("预算包含往返自驾的燃油或充电费及过路费" if round_trip_mode == "自驾"
                  else "预算包含往返机票、高铁及火车票费用")
    include_round_trip = c4.checkbox(cost_label,
                                     value=False, key="trip_include_round_trip")
    preference = st.text_input("旅行偏好", key="trip_preference", placeholder="例如：自然风光、慢节奏、亲子游")
    special = st.text_area("特殊要求", key="trip_special", placeholder="例如：希望去的景点有西湖、灵隐寺，想住在地铁站附近，避免早起", height=100)
    st.caption(f"全团总预算：{people} 人 × 人均 {budget:,} 元 = {people * budget:,} 元")
    weather_controls(destination)
    weather_place = st.session_state.get("selected_weather")
    search_meituan = st.checkbox("按最终行程查询美团（含每次修改，约 1–2 分钟）", key="trip_meituan")
    st.caption(f"美团查询范围：{SERVICES[round_trip_mode]}。是否计入预算不影响查询。")
    if search_meituan and round_trip_mode != "自驾" and (not origin.strip() or not start_date):
        st.warning("查询往返票需填写出发城市和出发日期，否则只查酒店。未填返程日期时按旅行天数推算。")
    if search_meituan:
        st.caption("本版行程会发送给美团，按住宿夜推荐商圈和酒店。请勿填写敏感信息。")
    st.caption("旅行需求将发送给智谱GLM和 DeepSeek。智谱GLM审查后，DeepSeek 最多自动修订两次，按实际调用计费。")
    use_amap = st.checkbox("使用高德规划每日市内路线")
    if use_amap:
        mode = st.radio("市内交通方式", list(MODES), format_func=mode_label, horizontal=True)
        st.caption("额外调用智谱GLM提取站点，再向高德查询城市、地点和路线。天数较多时查询可能较慢。")
    submitted = st.button("✨ 生成我的旅行计划", type="primary", use_container_width=True,
                          disabled=bool(date_error))

def generate(request, mode, **kwargs):
    with st.status("正在规划行程", expanded=True) as status:
        def report(stage):
            status.update(label=stage)
            status.write(stage)
        result = run_trip_workflow(request, progress=report, **kwargs)
        if mode:
            report("正在提取站点并查询高德路线")
            result["routes"] = plan_routes(request, result["final"], mode)
        status.update(label="行程生成完成", state="complete", expanded=False)
        return result


if submitted:
    if not destination.strip():
        st.warning("请先填写旅行目的地。")
    else:
        request = {"destination": destination.strip(), "days": int(days),
                   "round_trip_mode": round_trip_mode, "people": int(people), "budget": int(budget), "include_round_trip": include_round_trip,
                   "preference": preference.strip(), "special": special.strip(),
                   "origin": origin.strip(), "start_date": start_date.isoformat() if start_date else "",
                   "end_date": end_date.isoformat() if end_date else ""}
        try:
            result = generate(request, mode if use_amap else None,
                              search_meituan=search_meituan, weather_place=weather_place)
        except Exception as error:
            st.error(f"行程生成失败：{error}")
        else:
            st.session_state.trip = dict(request=request, weather=weather_place,
                                         mode=mode if use_amap else None, meituan=search_meituan,
                                         history=[], future=[], result=result)

if "trip" in st.session_state:
    trip = st.session_state.trip
    request, result = trip["request"], trip["result"]
    mode, search_meituan = trip["mode"], trip["meituan"]
    history = trip["history"]
    message = st.chat_input("想怎么改？例如把第二天改成室内活动，保留晚上的夜游")
    if message and message.strip():
        feedback = [item[0] for item in history] + [message.strip()]
        try:
            updated = generate(request, mode, search_meituan=search_meituan, weather_place=trip["weather"],
                               previous=result["final"], feedback=feedback)
        except Exception as error:
            st.error(f"修改失败，已保留上一版。请重新发送要求。{error}")
            st.text(message)
        else:
            history.append((feedback[-1], result))
            trip["future"].clear()
            trip["result"] = result = updated

    st.markdown(f"### 💬 第 {len(history)+1} 版旅行计划")
    st.caption("在底部输入修改要求，每次都会生成并审核完整行程。对话沿用生成时的表单。修改日期、人数、预算或服务选项后，请重新生成以开启新对话。")
    close_warning()
    back, forward, download = st.columns([1, 1, 2])
    back.button("← 上一版", disabled=not history, on_click=move_version, args=(-1,))
    forward.button("下一版 →", disabled=not trip["future"], on_click=move_version, args=(1,))
    if trip["future"]:
        st.caption("从本版成功生成新行程后，将替换后续版本。")
    if history:
        with st.expander("查看历次行程和修改要求"):
            for number, (comment, plan) in enumerate(history, 1):
                st.markdown(f"**第 {number} 版**")
                st.markdown(plan["final"])
                with st.chat_message("user"):
                    st.text(comment)
        st.text("本次修改要求：" + history[-1][0])
        if search_meituan:
            st.caption("每次修改都会按新行程重新查询美团。")
    st.markdown("### 📋 你的旅行需求")
    with st.container(border=True):
        st.markdown(f"**📍 目的地：** {request['destination']}　　**🗓️ 天数：** {request['days']} 天　　**👥 人数：** {request['people']} 人")
        st.write("往返方式：", request.get("round_trip_mode", "机票"))
        st.markdown(f"**💰 人均预算：** ¥{request['budget']:,}（{budget_scope(request)}）")
        st.markdown(f"**💛 旅行偏好：** {request['preference'] or '暂未填写'}")
        st.markdown(f"**📝 特殊要求：** {request['special'] or '暂无'}")

    if result["weather_warning"]:
        st.warning(result["weather_warning"])
    if result["weather"]:
        report = result["weather"]
        st.subheader("🌤️ " + report["城市"] + " · 每日天气与出行建议")
        st.dataframe(report["逐日预报"], hide_index=True)
        st.caption("来源 [Open-Meteo](https://open-meteo.com/) · 地名数据 GeoNames · "
                   "当地时间，降水概率为每日最大小时概率。预报会变化，临行前请重新查询。")
    st.markdown("### 🗺️ AI 每日行程")
    with st.expander("智谱GLM提取的旅行需求"):
        for key, label in (("preferences", "偏好"), ("constraints", "约束"), ("conflicts", "待确认")):
            st.text(label + "：" + "；".join(result["requirements"][key] or ["无"]))
    try:
        reviews = result["reviews"]
        if len(reviews) > 1:
            with st.expander("查看 DeepSeek 初稿"):
                st.markdown(result["draft"])
        with st.expander(f"智谱GLM审查记录（{len(reviews)} 轮）", expanded=bool(reviews[-1])):
            for number, issues in enumerate(reviews, 1):
                st.text(f"第 {number} 轮")
                for issue in issues or ["未发现需要修订的问题"]:
                    st.text("• " + issue)
        if reviews[-1]:
            st.warning("已达到两次修订上限，仍有待确认的问题，请查看最后一轮审查意见。")
        else:
            st.success(f"智谱GLM审查通过，DeepSeek 共修订 {len(reviews) - 1} 次。")
        st.markdown("#### 🧭 DeepSeek 最终行程")
        st.markdown(result["final"])
        if mode:
            st.markdown(f"#### 🧭 高德地图 · 默认{mode_label(mode)}")
            st.caption("按最终行程顺序查询。用时为查询时估算，不含游览与停留。请核对匹配的地点名称。")
            with st.spinner("正在提取站点并查询高德路线…"):
                if "routes" not in result:
                    result["routes"] = plan_routes(request, result["final"], mode)
                routes, warning = result["routes"]
            show_map = st.checkbox("显示每日景点连线地图", value=False, key=f"map_{id(result)}")
            st.caption("默认选取高德首个有效地点，请核对同名景点。修改单段交通方式后会自动更新该段。")
            for idx, day in enumerate(routes):
                st.write(f"第 {day['day']} 天 · {day['city']}")
                if not day["rows"]:
                    st.caption("缺少两个明确的同城站点，未计算路线。")
                    continue
                selected = list(day["points"])
                if any(day["choices"].values()):
                    with st.expander("核对或更换地点", expanded=None in day["points"]):
                        for pos, name in enumerate(day["stops"]):
                            opts = dict(day["choices"][name])
                            if not opts:
                                st.caption(f"{name} 没有可用坐标，请在对话中补充景点全名或所在区。")
                                continue
                            points = list(opts)
                            selected[pos] = st.selectbox(
                                name, points, index=points.index(day["points"][pos]),
                                format_func=lambda pt, opts=opts: (
                                    f"{pt[0]} · {opts[pt] or pt[1]}" if pt else "请选择地点"),
                                key=f"poi_{id(result)}_{idx}_{pos}")
                modes = []
                widths = [3, 3, 2, 2, 2]
                for col, title in zip(st.columns(widths), ["起点", "终点", "距离", "预计用时", "交通方式"]):
                    col.markdown(f"**{title}**")
                cells = []
                for leg, row in enumerate(day["rows"]):
                    cols = st.columns(widths)
                    cells.append([col.empty() for col in cols[:4]])
                    modes.append(cols[4].selectbox(
                        f"{row['起点']} 到 {row['终点']} 的交通方式", list(MODES),
                        format_func=mode_label, index=list(MODES).index(day["modes"][leg]), label_visibility="collapsed",
                        key=f"mode_{id(result)}_{idx}_{leg}"))
                if modes != day["modes"] or selected != day["points"]:
                    with st.spinner("正在更新受影响的路段…"):
                        revised, reason = recalculate(day, mode, selected, modes)
                    if reason:
                        st.warning(reason + " 以下仍为上次成功查询的结果。")
                    else:
                        routes[idx] = day = revised
                for leg, row in enumerate(day["rows"]):
                    for cell, field in zip(cells[leg], ["起点", "终点", "距离", "预计用时"]):
                        cell.write(row[field])
                    if row["状态"] not in MODES:
                        st.caption(f"第 {leg+1} 段 · {row['状态']}")
                if show_map:
                    route_map(day)
                if day["suggestion"]:
                    st.info("可选顺序（请自行核对预约及开放时间）：" + day["suggestion"])
                if day["count"]:
                    st.caption(f"已查到 {day['count']}/{len(day['rows'])} 段，"
                               f"仅已查路段合计 {day['km']:.2f} km，约 {day['minutes']} 分钟。")
            if warning:
                st.warning(warning)
        st.markdown("#### 🧪 工作流评价")
        evaluation = result["evaluation"]
        st.metric("完整性检查", f"{evaluation['score']} 分 ({evaluation['passed']}/{evaluation['total']})")
        for label, passed in evaluation["checks"].items():
            st.write(f"{'✅' if passed else '⚠️'} {label}")
        st.caption("评价只检查输出是否包含关键内容，不代表景点和事实已核实。AI 建议仅供参考。")
        with st.expander("查看任务交接记录"):
            for handoff in result["handoff"]:
                st.write(f"→ {handoff}")
        if search_meituan:
            st.markdown(f"#### 🏨 美团 · {service_label(request)}")
            if result["meituan_result"]:
                overview, hotels = split_hotel_details(result["meituan_result"])
                st.markdown(overview, unsafe_allow_html=False)
                for name, details in hotels:
                    with st.expander(f"酒店详情 · {name}"):
                        st.markdown(details, unsafe_allow_html=False)
                st.caption("价格与房态以平台实时信息为准。")
            elif result["meituan_error"]:
                st.error(f"美团查询未完成：{result['meituan_error']}")
    except Exception as error:
        st.error(f"行程生成失败：{type(error).__name__}: {error}")

    download.download_button("导出本版旅行计划 · HTML", export_html(request, result, len(history)+1),
                             file_name=f"TripMate-v{len(history)+1}.html", mime="text/html")
    download.caption("可离线打开，按 Ctrl+P 可另存为 PDF。")
