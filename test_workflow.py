import json
import unittest
from unittest.mock import Mock, patch

from workflow import run_trip_workflow

from budget_agent import BudgetAgent
from workflow import evaluate_itinerary


class WorkflowEvaluationTests(unittest.TestCase):
    def test_budget_categories_add_up(self):
        result = BudgetAgent().estimate({"budget": 5000, "people": 2, "days": 5})
        self.assertEqual(result["total"], 10000)
        self.assertEqual(sum(result["categories"].values()), result["total"])

    def test_complete_itinerary_scores_all_checks(self):
        text = "杭州 第1天 早餐 地铁 优化说明：减少折返"
        result = evaluate_itinerary({"destination": "杭州"}, text)
        self.assertEqual(result["score"], 100)

    def test_missing_items_are_reported(self):
        result = evaluate_itinerary({"destination": "杭州"}, "随便逛逛")
        self.assertEqual(result["score"], 0)
        result = evaluate_itinerary({"destination": "杭州"}, "杭州随便逛逛")
        self.assertEqual(result["score"], 20)
        self.assertFalse(result["checks"]["包含交通建议"])


@patch("review_agent.load_dotenv")
class KeyConfigTests(unittest.TestCase):
    @patch.dict("os.environ", {"REVIEW_API_KEY": "mock-glm"})
    def test_review_key(self, _dotenv):
        from review_agent import ReviewAgent
        self.assertEqual(ReviewAgent().key, "mock-glm")


@patch("review_agent.load_dotenv")
@patch("requests.post")
@patch.dict("os.environ", {"REVIEW_API_KEY": "mock-glm",
                           "DEEPSEEK_API_KEY": "mock-deepseek"})
class CollaborationTests(unittest.TestCase):
    form = dict(destination="大理", days=3, budget=2000, people=2, preference="", special="不爬山")
    needs = {"preferences": [], "constraints": ["不爬山"], "conflicts": []}

    @staticmethod
    def reply(content):
        if isinstance(content, dict):
            content = json.dumps(content)
        response = Mock()
        response.json.return_value = {"choices": [{"message": {"content": content}}]}
        return response

    def test_pass_first_time(self, post, _dotenv):
        post.side_effect = map(self.reply, [self.needs, "初稿", {"issues": []}])
        result = run_trip_workflow(self.form)
        self.assertEqual(result["final"], "初稿")
        self.assertEqual(post.call_count, 3)
        keys = [c.kwargs["headers"]["Authorization"] for c in post.call_args_list]
        self.assertEqual(keys, ["Bearer mock-glm", "Bearer mock-deepseek", "Bearer mock-glm"])

    def test_wrapped_json(self, post, _dotenv):
        needs = "```json\n" + json.dumps(self.needs) + "\n```"
        review = [{"type": "text", "text": '{"issues":[]}'}]
        post.side_effect = map(self.reply, [needs, "初稿", review])
        self.assertEqual(run_trip_workflow(self.form)["final"], "初稿")

    def test_empty_retry(self, post, _dotenv):
        post.side_effect = map(self.reply, [None, self.needs, "初稿", {"issues": []}])
        self.assertEqual(run_trip_workflow(self.form)["final"], "初稿")

    def test_bad_json_retry_limit(self, post, _dotenv):
        post.side_effect = map(self.reply, [self.needs, "初稿", "{", "{"])
        with self.assertRaisesRegex(RuntimeError, "行程审查.*JSON 语法错误"):
            run_trip_workflow(self.form)
        self.assertEqual(post.call_count, 4)

    def test_missing_choice(self, post, _dotenv):
        post.return_value.json.return_value = {"choices": []}
        with self.assertRaisesRegex(RuntimeError, "需求分析.*choices"):
            run_trip_workflow(self.form)

    def test_revision(self, post, _dotenv):
        post.side_effect = map(self.reply, [self.needs, "旧版", {"issues": ["取消登山"]},
                                            "新版", {"issues": []}])
        result = run_trip_workflow(self.form)
        self.assertEqual(result["final"], "新版")
        self.assertEqual(result["draft"], "旧版")
        prompt = post.call_args_list[3].kwargs["json"]["messages"][1]["content"]
        self.assertIn("取消登山", prompt)
        self.assertIn("旧版", prompt)

    def test_limit(self, post, _dotenv):
        issue = {"issues": ["待解决"]}
        post.side_effect = map(self.reply, [self.needs, "A", issue, "B", issue, "C", issue])
        result = run_trip_workflow(self.form)
        self.assertEqual(result["final"], "C")
        self.assertEqual(result["reviews"][-1], ["待解决"])
        self.assertEqual(post.call_count, 7)

    def test_invalid_review(self, post, _dotenv):
        post.side_effect = map(self.reply, [self.needs, "初稿", {}])
        with self.assertRaisesRegex(RuntimeError, "issues"):
            run_trip_workflow(self.form)


if __name__ == "__main__":
    unittest.main()
