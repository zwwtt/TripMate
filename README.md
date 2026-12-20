# TripMate｜AI 智能旅行规划助手

一个基于 Streamlit 和 DeepSeek 的旅行规划课程项目。当前版本包含 DeepSeek 行程规划 Agent、DeepSeek 行程审查 Agent、按固定比例估算预算的 Python Agent，以及接入高德地图 Web 服务 API 的路线查询 Agent 和接入美团旅行助手的机酒查询 Agent。

## 本地运行

需要安装 Python 3.10 或更新版本。

```powershell
python -m pip install -r requirements.txt
```

复制 `.env.example` 为 `.env`，在 `.env` 中填入自己的密钥：

```text
DEEPSEEK_API_KEY=你的DeepSeek_API_Key
REVIEW_API_KEY=第二个大模型的Key
REVIEW_BASE_URL=https://open.bigmodel.cn/api/paas/v4
REVIEW_MODEL=glm-4-flash
AMAP_API_KEY=你的高德Web服务Key
MEITUAN_TRAVEL_TOKEN=你的美团旅行助手Token
```

- **DeepSeek API Key**（必需）：platform.deepseek.com 申请，用于行程规划。
- **第二个大模型 Key**（可选，审查 Agent 用）：默认配置智谱 GLM-4-Flash（免费，open.bigmodel.cn 申请）。任何兼容 OpenAI 格式的模型都可以，改 `REVIEW_BASE_URL` 和 `REVIEW_MODEL` 即可。未配置时自动降级回 DeepSeek。
- **高德 Web 服务 Key**（可选，查路线时填）：lbs.amap.com 注册并实名后，在控制台创建应用、添加 Key，服务平台必须选「Web 服务」。
- **美团旅行助手 Token**（可选，查机酒时填）：developer.meituan.com 登录后，在个人开发者控制台创建 Token。还需安装 CLI：`npm install --global @meituan-travel/travel-cli`。

启动网页：

```powershell
python -m streamlit run app.py
```

浏览器访问 <http://localhost:8501>。

## 安全提示

不要把 `.env`、API Key 或其他密钥提交到 Git 仓库。`.gitignore` 已忽略 `.env`。团队成员应使用自己的 API Key。

## 项目文件

- `app.py`：Streamlit 网页和 Agent 调度
- `workflow.py`：工作流编排、任务交接记录与完整性评价
- `planner_agent.py`：调用 DeepSeek 生成行程
- `budget_agent.py`：预算分类和估算
- `review_agent.py`：复核并优化行程草案
- `amap_agent.py`：调用高德 Web 服务 API 做地理编码与路径规划
- `meituan_agent.py`：通过美团旅行助手 CLI 查询机票和酒店价格
- `requirements.txt`：Python 依赖
- `.env.example`：环境变量模板
