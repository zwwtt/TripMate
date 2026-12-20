import streamlit as st
from workflow import run_trip_workflow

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

st.markdown("### 🧭 你的旅行灵感")
st.caption("填写几项简单信息，先整理好你的旅行需求。")
with st.container(border=True):
    c1, c2 = st.columns([2, 1])
    destination = c1.text_input("旅行目的地", placeholder="例如：云南大理")
    days = c2.number_input("旅行天数", min_value=1, max_value=60, value=3, step=1)
    c_origin, c_start, c_end = st.columns(3)
    origin = c_origin.text_input("出发城市（查询机票时填写）", placeholder="例如：上海")
    start_date = c_start.text_input("出发日期（YYYY-MM-DD）", placeholder="例如：2026-07-10")
    end_date = c_end.text_input("返程日期（YYYY-MM-DD）", placeholder="例如：2026-07-13")
    c3, c4 = st.columns(2)
    people = c3.number_input("出行人数", min_value=1, max_value=50, value=2, step=1)
    budget = c4.number_input("人均预算（元）", min_value=0, value=5000, step=500)
    preference = st.text_input("旅行偏好", placeholder="例如：自然风光、慢节奏、亲子游")
    special = st.text_area("特殊要求", placeholder="例如：希望住在交通方便的地方，避免早起", height=100)
    search_route = st.checkbox("调用高德地图查询出发地到目的地的真实路线")
    search_meituan = st.checkbox("同时查询美团机票与酒店价格（可能需要约 1–2 分钟）")
    submitted = st.button("✨ 生成我的旅行计划", type="primary", use_container_width=True)

if submitted:
    if not destination.strip():
        st.warning("请先填写旅行目的地。")
    else:
        request = {"destination": destination.strip(), "days": int(days),
                   "people": int(people), "budget": int(budget),
                   "preference": preference.strip(), "special": special.strip(),
                   "origin": origin.strip(), "start_date": start_date.strip(),
                   "end_date": end_date.strip()}
        st.markdown("### 📋 你的旅行需求")
        with st.container(border=True):
            st.markdown(f"**📍 目的地：** {request['destination']}　　**🗓️ 天数：** {request['days']} 天　　**👥 人数：** {request['people']} 人")
            st.markdown(f"**💰 人均预算：** ¥{request['budget']:,}")
            st.markdown(f"**💛 旅行偏好：** {request['preference'] or '暂未填写'}")
            st.markdown(f"**📝 特殊要求：** {request['special'] or '暂无'}")

        try:
            with st.spinner("工作流运行中：预算 → 规划 → 审查 → 评价 → 工具调用…"):
                result = run_trip_workflow(request, search_meituan=search_meituan,
                                           search_route=search_route)
        except Exception as error:
            st.error(f"行程生成失败：{type(error).__name__}: {error}")
            st.stop()

        st.markdown("### 💰 预算 Agent 估算")
        st.caption("按人均预算 × 人数计算总额，并按参考比例拆分；实际花费会因目的地和季节变化。")
        metric1, metric2, metric3 = st.columns(3)
        metric1.metric("团队总预算", f"¥{result['budget']['total']:,}")
        metric2.metric("人均每日预算", f"¥{result['budget']['per_day']:,}")
        metric3.metric("出行人数", f"{request['people']} 人")
        st.write("　 · 　".join(f"**{name}** ¥{amount:,}" for name, amount in result["budget"]["categories"].items()))

        st.markdown("### 🗺️ AI 每日行程")
        st.caption("规划 Agent 生成初稿后，审查 Agent 会复核预算、节奏与特殊要求。")
        try:
            st.markdown("#### 🧭 规划 Agent 初稿")
            st.markdown(result["draft"] if result["draft"] else "（规划 Agent 返回了空内容。）")
            st.markdown("#### ✅ 审查 Agent 优化结果")
            st.caption(f"审查模型：{result.get('review_model', 'DeepSeek')}")
            st.markdown(result["final"] if result["final"] else "（审查 Agent 返回了空内容。）")
            st.markdown("#### 🧪 工作流评价")
            evaluation = result["evaluation"]
            st.metric("完整性检查", f"{evaluation['score']} 分 ({evaluation['passed']}/{evaluation['total']})")
            for label, passed in evaluation["checks"].items():
                st.write(f"{'✅' if passed else '⚠️'} {label}")
            st.caption("评价只检查输出是否包含关键内容，不代表景点和事实已核实。AI 建议仅供参考。")
            with st.expander("查看任务交接记录"):
                for handoff in result["handoff"]:
                    st.write(f"→ {handoff}")
            if search_route:
                st.markdown("#### 🚗 高德地图路线查询")
                if result["route_result"]:
                    st.markdown(result["route_result"])
                elif result["route_error"]:
                    st.error(f"路线查询未完成：{result['route_error']}")
            if search_meituan:
                st.markdown("#### 🏨 美团机酒价格查询")
                if result["meituan_result"]:
                    meituan_markdown = (
                        result["meituan_result"]
                        .replace("<answer>", "")
                        .replace("</answer>", "")
                        .strip()
                    )
                    st.markdown(meituan_markdown, unsafe_allow_html=False)
                elif result["meituan_error"]:
                    st.error(f"美团查询未完成：{result['meituan_error']}")
        except Exception as error:
            st.error(f"行程生成失败：{type(error).__name__}: {error}")
