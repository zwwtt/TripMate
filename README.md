# TripMate｜AI 智能旅行规划助手

一个基于大语言模型 + 多 Agent 协作的智能旅行规划系统。用户输入目的地、天数、人数、预算和偏好，系统自动生成包含每日行程、预算拆分、交通、餐饮的完整方案，并可叠加真实平台数据（高德路线、美团机酒、Open-Meteo 天气）。

**最终版 = 三位成员迭代合并**：以队友迭代的交互与业务增强为骨架，整合天气能力；模型冲突按约定保留智谱 GLM（替换千问）；美团查询保留经实测可用的 requests 直连版。

## 核心能力

- **双大模型协作**：DeepSeek 负责行程规划与基于意见的修订；智谱 GLM-4-Flash（免费）负责需求提取与独立审查，两者相互制衡。
- **多轮对话**：生成后可在页面底部继续提修改要求（如"第二天改成室内活动"），系统结合上一版与历次反馈重新规划，支持"上一版/下一版"切换。
- **真实平台数据**：高德市内路线与景点连线地图、美团往返机票/火车票与酒店报价、Open-Meteo 逐日天气与穿衣/雨天建议。
- **预算区分**：表单填人均预算，程序换算全团总预算，明确区分"含/不含往返交通"。
- **可导出**：导出离线 HTML，浏览器打开后 Ctrl+P 可另存为 PDF。
- **自验证**：32 个 mock 单元测试 + 一键自验证脚本，不联网、不消耗额度。

## 本地运行

需要 Python 3.10 或更新版本。

```powershell
python -m pip install -r requirements.txt
```

复制 `.env.example` 为 `.env`，填入密钥：

```text
DEEPSEEK_API_KEY=你的DeepSeek_API_Key
REVIEW_API_KEY=第二个大模型的Key
REVIEW_BASE_URL=https://open.bigmodel.cn/api/paas/v4
REVIEW_MODEL=glm-4-flash
AMAP_API_KEY=你的高德Web服务Key
MEITUAN_TRAVEL_TOKEN=你的美团旅行助手Token
```

- **DeepSeek API Key**（必需）：platform.deepseek.com 申请，行程规划用。
- **第二个大模型 Key**（必需）：默认智谱 GLM-4-Flash（免费，open.bigmodel.cn 申请）；任何兼容 OpenAI 接口格式的模型都可，改 `REVIEW_BASE_URL` / `REVIEW_MODEL` 即可。
- **高德 Web 服务 Key**（可选）：lbs.amap.com 实名后创建应用、添加 Key，服务平台选「Web 服务」。`AMAP_KEY` 变量名也兼容。
- **美团 Token**（可选）：developer.meituan.com 个人开发者控制台创建。使用 requests 直连接口，无需 CLI。

启动网页：

```powershell
python -m streamlit run app.py
```

浏览器访问 <http://localhost:8501>。

## 自验证

```powershell
python -m unittest discover -v
python .workbuddy/skills/tripmate/scripts/selfcheck.py
```

测试均为 mock，不调用真实接口。评价分数只检查输出完整性，不代表事实核实；真实接口可用性需在网页中实际生成一次确认。

## 作为 WorkBuddy Skill 使用

项目内 `.workbuddy/skills/tripmate/` 是符合 WorkBuddy 规范的技能包，已通过校验并打包为 `tripmate.zip`。导入 WorkBuddy 后，可直接用自然语言触发"生成旅行计划""跑自验证"等任务。详见该目录的 `SKILL.md`。

## 安全提示

不要把 `.env`、API Key 或其他密钥提交到 Git 仓库。`.gitignore` 已忽略 `.env`。团队成员应使用自己的 API Key；演示结束后建议重置出现过的密钥。

## 项目文件

- `app.py`：Streamlit 网页、多轮对话与 Agent 调度
- `workflow.py`：工作流编排、任务交接记录与完整性评价
- `planner_agent.py`：DeepSeek 行程规划与修订
- `review_agent.py`：智谱 GLM 需求提取与独立审查
- `budget_agent.py`：人均/全团预算分类与估算
- `amap_agent.py`：高德路线查询、站点提取与地图
- `meituan_agent.py`：美团机酒查询（requests 直连）
- `weather_agent.py`：Open-Meteo 天气与出行建议
- `travel_config.py`：环境变量与 Node.js 路径兼容
- `trip_view.py`：路线地图、关闭提醒与 HTML 导出
- `test_*.py`：32 个自验证单元测试
- `.workbuddy/skills/tripmate/`：WorkBuddy 技能包
- `.env.example`：环境变量模板

### 本地模型配置与安全

复制 `.env.example` 为 `.env`，填写自己的 `DEEPSEEK_API_KEY` 和 `REVIEW_API_KEY`。不要将密钥写入源码、截图或提交到 Git。模型名可通过 `DEEPSEEK_MODEL`、`REVIEW_MODEL` 配置。

运行 `python check_models.py` 检查配置是否存在。运行 `python check_models.py --live` 会向两个模型服务发送简短请求，可能产生费用。成功后用 `streamlit run app.py` 启动工作台。模型连通性检查不覆盖高德、美团等外部服务，也不保证完整行程生成成功。

如果密钥曾发到聊天、日志或公开仓库，请立即在服务商控制台撤销并重新生成。
