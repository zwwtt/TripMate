---
name: tripmate
description: 多 Agent 协作的智能旅行规划系统。当用户需要生成中文旅行行程、做预算拆分、查询真实机票酒店价格、规划市内交通路线、按天气调整行程，或需要对 TripMate 项目做自验证/运行测试时，应使用本技能。触发词：旅行计划、行程规划、旅行预算、机酒查询、路线规划、TripMate、自测。
agent_created: true
---

# TripMate 智能旅行规划技能

## 概述

TripMate 是一个基于大语言模型 + 多 Agent 协作的旅行规划系统。它把"生成旅行方案"拆解为需求提取、预算估算、行程规划、独立审查、完整性评价五个阶段，并可叠加三个平台工具：高德地图路线、美团机酒价格、Open-Meteo 天气。规划用 DeepSeek，需求提取与审费用第二个大模型（默认智谱 GLM-4-Flash，OpenAI 兼容接口可切换）。

## 何时使用

- 用户给出目的地、天数、人数、预算、偏好，要求生成完整旅行方案。
- 用户要求查询真实机酒价格、市内交通路线、按天气调整行程并给穿衣建议。
- 用户要求对本项目做自动化验证、跑测试、检查功能是否正常。

## 使用方式

### 1. 启动网页界面

在项目根目录（本技能位于 `<项目根>/.workbuddy/skills/tripmate`，项目根即其上两级）执行：

```bash
python -m streamlit run app.py
```

访问 `http://localhost:8501`。首次运行需把 `.env.example` 复制为 `.env` 并填入密钥：
`DEEPSEEK_API_KEY`（必需）、`REVIEW_API_KEY`（必需，第二个模型）、`AMAP_API_KEY` 与 `MEITUAN_TRAVEL_TOKEN`（可选）。

### 2. 直接调用工作流（不经过网页）

```python
from workflow import run_trip_workflow
request = {"destination": "武汉", "days": 3, "people": 2, "budget": 5000,
           "preference": "自然风光", "special": "", "origin": "上海",
           "start_date": "2026-12-25", "end_date": "2026-12-27",
           "round_trip_mode": "机票", "include_round_trip": False}
result = run_trip_workflow(request, search_meituan=True)
print(result["final"], result["evaluation"])
```

`run_trip_workflow` 的可选参数：`search_meituan`（查机酒）、`weather_place`（天气地点字典）、`previous` + `feedback`（基于上一版做多轮修改）、`progress`（进度回调）。

### 3. 自验证（代码自己验证自己）

```bash
python -m unittest discover -v
```

或运行汇总脚本（同时检查依赖、密钥、Agent 链路并输出报告）：

```bash
python scripts/selfcheck.py
```

测试均为 mock，不消耗真实 API 额度，也不依赖网络。详细测试说明见 `references/testing.md`。

## 工作流阶段

1. **本地预算工具** `budget_agent.py`：按人均预算 × 人数算全团预算，按固定比例拆分五类，区分人均/全团、含/不含往返交通。
2. **需求提取** `review_agent.py` 的 `RequirementAgent`：从表单与历次反馈提取偏好、约束、冲突（JSON 输出）。
3. **行程规划** `planner_agent.py`：DeepSeek 生成逐日初稿；有修改意见时基于上一版优化。
4. **独立审查** `review_agent.py` 的 `ItineraryReviewAgent`：第二个模型审查，提出可修正的 issues；DeepSeek 最多修订两轮。
5. **平台工具**（可选）：`amap_agent.py` 提取站点并查相邻路线，`meituan_agent.py` 查往返机酒与酒店，`weather_agent.py` 按日期取 Open-Meteo 预报并给穿衣/雨天建议。
6. **完整性评价** `workflow.py`：确定性检查输出是否含关键内容（只查完整性，不验证事实）。

## 多轮修改与导出

网页支持在底部对话区输入修改要求（如"第二天改成室内活动"），系统结合上一版与历次反馈重新生成并审查，支持"上一版/下一版"切换与导出离线 HTML（`trip_view.py`）。关闭/刷新页面前请先导出。

## 安全与质量约束

- 不编造营业时间、票价、交通时长；不确定信息标注需出行前核实。
- 预算明确标注为估算；评价分数只代表完整性，不代表事实核实。
- Agent 返回空内容或报错时显式暴露，不静默用编造内容替代。
- 密钥只从环境变量或 `.env` 读取，禁止写入仓库；分享前移除 `.env`。

## 资源

- `scripts/selfcheck.py`：一键自验证脚本。
- `references/architecture.md`：系统架构与 Agent 职责说明。
- `references/testing.md`：测试用例清单与运行说明。
