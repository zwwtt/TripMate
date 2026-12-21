import unittest
from unittest.mock import patch

import requests

from amap_agent import Amap, plan_routes


class RouteTests(unittest.TestCase):
    def test_missing_key(self):
        with patch("amap_agent.windows_user_value", return_value=""), patch.dict("os.environ", {"AMAP_KEY": "", "AMAP_API_KEY": ""}), patch("amap_agent.dotenv_values", return_value={}), patch("requests.post") as post:
            self.assertIn("AMAP", plan_routes({}, "", "步行")[1])
            post.assert_not_called()

    def test_ambiguous_stop_no_shortcut(self):
        client = Amap("test", "步行")
        with patch.object(client, "get", return_value={"pois": [{"name": "公园"}]*2}):
            self.assertIsNone(client.locate("杭州", "公园"))
        points = [("甲", "1,1"), None, ("乙", "2,2")]
        with patch.object(client, "locate", side_effect=points), patch.object(client, "route") as route:
            day = client.plan_day({"day": 1, "city": "杭州", "stops": ["甲", "公园", "乙"]})
            self.assertEqual(day["count"], 0)
            route.assert_not_called()

    def test_modes(self):
        for mode in ["公交", "驾车", "步行"]:
            client = Amap("test", mode)
            field = "transits" if mode == "公交" else "paths"
            data = {"route": {field: [{"distance": "1200", "duration": "360"}]}}
            with patch.object(client, "get", return_value=data):
                self.assertEqual(client.route("杭州", "1,1", "2,2"), (1200, 360))

    def test_order_verified_with_duration(self):
        client = Amap("test", "驾车")
        points = [(str(i), f"{i},1") for i in (1, 3, 2, 4)]
        with patch.object(client, "route", return_value=(300, 60)):
            self.assertIn("1 → 2 → 3 → 4", client.faster_order("杭州", points, 300))
            self.assertFalse(client.faster_order("杭州", points, 120))

    @patch("requests.get", side_effect=requests.Timeout("key=secret"))
    def test_redaction(self, get):
        client = Amap("secret", "步行")
        self.assertIsNone(client.locate("杭州", "西湖"))
        self.assertTrue(client.stop_reason)
        self.assertNotIn("secret", client.stop_reason)

    def test_sight_and_manual_choice(self):
        client = Amap("test", "公交")
        pois = [{"name": "成都杜甫草堂博物馆", "location": "104,30", "type": "风景名胜"},
                {"name": "杜甫草堂停车场", "location": "104,31", "type": "停车场"}]
        with patch.object(client, "get", return_value={"pois": pois}):
            self.assertEqual(client.locate("成都市", "杜甫草堂")[0], "成都杜甫草堂博物馆")
            with patch.object(client, "route", return_value=None):
                day = client.plan_day(dict(day=1, city="成都市", stops=["人民公园", "杜甫草堂"]))
        self.assertEqual(day["points"][0], day["choices"]["人民公园"][0][0])
        with patch.object(client, "route", return_value=(1200, 600)):
            revised = client.plan_day(day, [("人民公园", "104,32"), day["points"][1]])
        self.assertEqual(revised["rows"][0]["预计用时"], "10 分钟")

    def test_single_mode_change(self):
        client = Amap("test", "公交")
        points = [("甲", "1,1"), ("乙", "2,2"), ("丙", "3,3")]
        with patch.object(client, "route", return_value=(1000, 600)):
            original = client.plan_day(dict(day=1, city="杭州", stops=["甲","乙","丙"]), points)
        with patch.object(client, "route", return_value=(500, 420)) as route:
            updated = client.plan_day(original, points, ["公交", "步行"])
            route.assert_called_once_with("杭州", "2,2", "3,3", "步行")
        self.assertEqual([r["状态"] for r in updated["rows"]], ["公交", "步行"])
        self.assertEqual(updated["minutes"], 17)
        self.assertEqual(updated["km"], 1.5)
