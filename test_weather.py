import unittest
from unittest.mock import patch

from weather_agent import trip_weather, WeatherError
from workflow import run_trip_workflow


PLACE = dict(name="大理", latitude=25.6, longitude=100.2)
FORM = dict(destination="大理", start_date="2026-06-01", days=3, people=2,
            budget=3000, preference="", special="")
DATA = {"daily": {"time": ["2026-06-02", "2026-06-03"], "weather_code": [95, 0],
                  "temperature_2m_max": [None, 35], "precipitation_probability_max": [80, 0]}}


class WeatherTests(unittest.TestCase):
    @patch("weather_agent.fetch", return_value=DATA)
    def test_partial_dates(self, fetch):
        report, warning = trip_weather(FORM, PLACE)
        self.assertTrue(warning)
        a, b = report["逐日预报"]
        self.assertEqual(a["天数"], 2)
        self.assertIn("室内", a["建议"])
        self.assertIn("高温", b["建议"])
        self.assertEqual(b["降水概率%"], 0)
        self.assertIsNone(trip_weather(dict(FORM, start_date="2027-01-01"), PLACE)[0])

    @patch("weather_agent.fetch", side_effect=WeatherError("超时"))
    def test_failure(self, fetch):
        for change in ({"start_date": ""}, {"end_date": "2026-06-12"}, {}):
            report, warning = trip_weather(dict(FORM, **change), PLACE)
            self.assertIsNone(report)
            self.assertTrue(warning)
        fetch.assert_called_once()

    @patch("weather_agent.fetch", return_value=DATA)
    @patch("workflow.RequirementAgent")
    @patch("workflow.TripPlannerAgent")
    @patch("workflow.ItineraryReviewAgent")
    def test_revision_keeps_weather(self, reviewer, planner, analyzer, fetch):
        analyzer.return_value.analyze.return_value = {}
        planner.return_value.plan.side_effect = ["户外", "室内"]
        reviewer.return_value.review.side_effect = [["改为室内"], []]
        result = run_trip_workflow(FORM, weather_place=PLACE)
        self.assertEqual(result["final"], "室内")
        for call in planner.return_value.plan.call_args_list:
            self.assertEqual(call.kwargs["requirements"]["天气"]["逐日预报"][0]["天气"], "雷暴")
        self.assertEqual(reviewer.return_value.review.call_args.args[-1]["天气"], result["weather"])
