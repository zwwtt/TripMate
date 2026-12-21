import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from review_agent import model_form


class TripFormTests(unittest.TestCase):
    def test_budget_units(self):
        form = model_form(dict(budget=5000, people=2))
        self.assertNotIn("budget", form)
        self.assertEqual(form["全程人均预算（元）"], 5000)
        self.assertEqual(form["全程全团总预算（元）"], 10000)

    @patch("weather_agent.cities", new=lambda query: [])
    def test_weather_toggle(self):
        app = AppTest.from_file("app.py").run()
        app.text_input(key="trip_destination").set_value("杭州")
        app.text_input(key="trip_origin").set_value("上海")
        app.number_input(key="trip_budget").set_value(3600)
        for enabled in (True, False, True):
            app.checkbox(key="use_weather").set_value(enabled).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.text_input(key="trip_destination").value, "杭州")
            self.assertEqual(app.text_input(key="trip_origin").value, "上海")
            self.assertEqual(app.number_input(key="trip_budget").value, 3600)

    @patch("review_agent.ItineraryReviewAgent.review", return_value=[])
    @patch("review_agent.RequirementAgent.analyze",
           side_effect=lambda req: dict(preferences=[], constraints=[], conflicts=[]))
    @patch("planner_agent.TripPlannerAgent.plan",
           side_effect=["杭州初稿", "杭州二版", "杭州三版", RuntimeError("超时"), "新行程"])
    def test_conversation(self, plan, analyze, review):
        app = AppTest.from_file("app.py").run()
        app.text_input(key="trip_destination").set_value("杭州")
        app.button[0].click().run()
        for message in ("加西湖", "晚起", "去博物馆"):
            app.chat_input[0].set_value(message).run()
            self.assertFalse(app.exception)
        trip = app.session_state["trip"]
        self.assertEqual(trip["result"]["final"], "杭州三版")
        self.assertEqual(len(trip["history"]), 2)
        self.assertEqual(plan.call_args_list[2].kwargs["previous"], "杭州二版")
        self.assertEqual(review.call_args.args[3]["用户修改要求"], ["加西湖", "晚起"])
        self.assertEqual(review.call_count, 3)
        app.button[1].click().run()
        self.assertEqual(app.session_state["trip"]["result"]["final"], "杭州二版")
        app.button[2].click().run()
        self.assertEqual(app.session_state["trip"]["result"]["final"], "杭州三版")
        self.assertEqual(plan.call_count, 4)
        self.assertFalse(app.exception)
        app.button[0].click().run()
        self.assertEqual(app.session_state["trip"]["history"], [])

    def test_map_export(self):
        from trip_view import route_map, export_html
        day = dict(day=1, city="成都", rows=[], points=[("甲", "104,30"), None, ("乙", "104.1,30.1")])
        with patch("trip_view.st.pydeck_chart") as chart, patch("trip_view.st.caption"):
            route_map(day)
            deck = chart.call_args.args[0]
            self.assertEqual(len(deck.layers[0].data), 0)
            self.assertIn("ScatterplotLayer", deck.to_json())
        request = dict(destination="成都", days=1, people=2, budget=500, preference="", special="")
        result = dict(final="<script>alert(1)</script>", budget=dict(total=1000, categories={}),
                      reviews=[[]], routes=([day], ""))
        html = export_html(request, result, 2)
        self.assertNotIn("<script>", html)
        self.assertIn("第 2 版", html)

    def test_travel_settings(self):
        import tempfile
        import os
        from pathlib import Path
        from travel_config import setting, travel_command
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True),                 patch("travel_config.windows_user_value", return_value=""),                 patch("travel_config.machine_value", return_value=""),                 patch("travel_config.ENV_FILE", Path(tmp) / ".env"):
            node = Path(tmp) / "custom node" / "node.exe"
            entry = node.parent / "node_modules/@meituan-travel/travel-cli/mttravel-bundle.cjs"
            entry.parent.mkdir(parents=True)
            entry.touch()
            node.touch()
            (Path(tmp) / ".env").write_text(f"NODE_EXE={node}\nMEITUAN_TRAVEL_TOKEN=local", encoding="utf-8-sig")
            self.assertEqual(setting("MEITUAN_TRAVEL_TOKEN"), "local")
            os.environ["MEITUAN_TRAVEL_TOKEN"] = "env"
            self.assertEqual(setting("MEITUAN_TRAVEL_TOKEN"), "env")
            if os.name == "nt":
                self.assertEqual(travel_command(), [str(node), str(entry)])

    def test_hotel_table_export(self):
        from meituan_agent import compact_offers
        from trip_view import export_html
        offers = compact_offers("### 第一天 湖滨商圈\n![房间](https://example.com/a)\n价格：**￥<100起/晚**\n交通：停车场 近地铁")
        html = export_html(dict(destination="杭州", people=2, days=2, budget=1500),
                           dict(final="## 西湖", budget=dict(total=3000), reviews=[[]], meituan_result=offers), 1)
        for value in ("<table>", "￥&lt;100起/晚", "停车场 近地铁", "<h2>西湖</h2>"):
            self.assertIn(value, html)
        self.assertNotIn("example.com", html)

    def test_hotel_links_and_transit_label(self):
        from meituan_agent import compact_offers, split_hotel_details
        from trip_view import mode_label
        self.assertEqual(mode_label("公交"), "公共交通（含地铁）")
        self.assertEqual(mode_label("步行"), "步行")
        text = "湖滨\n### 酒店详情：甲店\n[![甲](photo)](https://example.com/hotel)\n近地铁\n### 酒店详情：乙店\n暂无直达链接"
        summary, hotels = split_hotel_details(compact_offers(text))
        self.assertEqual(summary, "湖滨")
        self.assertEqual(len(hotels), 2)
        self.assertIn("[查看酒店详情](https://example.com/hotel)", hotels[0][1])
        self.assertEqual(hotels[1], ("乙店", "暂无直达链接"))

    def test_round_trip_budget(self):
        from budget_agent import BudgetAgent
        from review_agent import model_form
        app = AppTest.from_file("app.py").run()
        self.assertFalse(app.checkbox(key="trip_include_round_trip").value)
        app.checkbox(key="trip_include_round_trip").check().run()
        self.assertTrue(app.checkbox(key="trip_include_round_trip").value)
        for enabled, category, prefix in [(True, "市内及往返交通", "含"), (False, "市内交通", "不含")]:
            form = dict(budget=5000, people=2, days=3, include_round_trip=enabled)
            plan = BudgetAgent().estimate(form)
            self.assertEqual(plan["total"], 10000)
            self.assertIn(category, plan["categories"])
            self.assertTrue(model_form(form)["预算范围"].startswith(prefix))

    @patch("meituan_agent.setting", return_value="test")
    @patch("meituan_agent.requests.post")
    def test_round_trip_modes(self, post, token):
        from meituan_agent import MeituanTravelAgent
        from budget_agent import budget_scope
        post.return_value.json.return_value = {"result": "SUCCESS", "data": "ok"}
        form = dict(origin="上海", destination="杭州", start_date="2027-01-30", days=3, people=2)
        for mode, expected in [("机票", "航班"), ("高铁/火车", "车次"), ("自驾", "仅查酒店")]:
            form["round_trip_mode"] = mode
            MeituanTravelAgent().search(form)
            query = post.call_args.kwargs["json"]["query"]
            self.assertIn(expected, query)
            if mode != "自驾":
                self.assertIn("2027-01-30 上海→杭州", query)
                self.assertIn("2027-02-01 杭州→上海", query)
            else:
                self.assertNotIn("去程：", query)
                self.assertIn("过路费", budget_scope(form))

    def test_transport_options(self):
        app = AppTest.from_file("app.py").run()
        self.assertEqual(app.radio(key="trip_round_trip_mode").value, "机票")
        app.radio(key="trip_round_trip_mode").set_value("高铁/火车").run()
        self.assertTrue(any("往返火车票" in c.value for c in app.caption))
        app.radio(key="trip_round_trip_mode").set_value("自驾").run()
        self.assertIn("自驾", app.checkbox(key="trip_include_round_trip").label)
        self.assertFalse(app.exception)
