# TripMate 系统架构

## 分层

```
用户（Streamlit 网页 app.py）
        ↓
工作流编排（workflow.py run_trip_workflow）
        ↓
┌───────────────┬────────────────┬──────────────────┐
│ 本地工具       │ 大语言模型      │ 平台工具（可选）   │
│ budget_agent  │ planner_agent  │ amap_agent        │
│               │ review_agent   │ meituan_agent     │
│               │                │ weather_agent     │
└───────────────┴────────────────┴──────────────────┘
        ↓
本地评价器（workflow.py evaluate_itinerary）+ 导出（trip_view.py）
```

## Agent 与工具职责

| 组件 | 角色 | 模型/接口 | 输入 → 输出 |
|---|---|---|---|
| budget_agent | 本地预算工具 | 纯 Python | 表单 → 全团预算+五类拆分 |
| review_agent.RequirementAgent | 需求提取 | 第二个大模型（智谱 GLM） | 表单+历史反馈 → 偏好/约束/冲突 |
| planner_agent | 行程规划 | DeepSeek | 需求+预算 → 逐日初稿 |
| review_agent.ItineraryReviewAgent | 独立审查 | 第二个大模型（智谱 GLM） | 初稿+需求 → issues 列表 |
| amap_agent | 市内路线 | 高德 Web 服务 API | 定稿站点 → 分段路线/地图 |
| meituan_agent | 机酒查询 | 美团开放接口（requests 直连） | 定稿+往返偏好 → 真实机酒报价 |
| weather_agent | 天气建议 | Open-Meteo（免密钥） | 日期+地点 → 逐日预报+穿衣建议 |
| trip_view | 展示/导出 | 纯 Python（pydeck/HTML） | 结果 → 交互地图/离线 HTML |

## 关键设计

- **双模型分工**：规划与"基于意见的修订"用 DeepSeek（擅长长文本生成）；需求提取与独立审查用第二个模型（默认智谱 GLM-4-Flash，免费），两者相互制衡。
- **失效降级**：审查模型未配置时给出明确错误提示，不静默用编造内容替代。
- **人预算 vs 总预算**：表单填人均预算，程序换算全团总预算；审查提示中明确区分"全团额度"与"人均每日额度"，纠正混淆。
- **多轮修改**：每轮把上一版 + 历次反馈交给需求 Agent，最新要求覆盖冲突旧偏好；支持版本回退。
- **自验证**：所有核心逻辑有 unittest（mock 模型接口），`selfcheck.py` 一键汇总检查结果。
