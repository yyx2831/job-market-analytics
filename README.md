# 📊 城市岗位大数据分析平台

> Python 全栈项目 · 11,476 岗位 · 10 来源 · 19 Tab 仪表盘 · RAG 问答 · Agent 工具调用 · 薪资预测 · 简历匹配 · 岗位推送 · 智能报告 · 薪资谈判 · 求职助手 · 时序快照 · 智能周报

## 功能概览

| 模块 | 功能 | 技术栈 |
|------|------|--------|
| 数据采集 | 51job + 阿里/小米/美团/网易/字节/腾讯/百度 | xbrowser + CDP + API + HTML 解析 |
| 数据分析 | 19 Tab 仪表盘 · 8 张图表 · Excel 导出 · 多页应用 | Streamlit + Plotly |
| 薪资预测 | 分位数回归 P10~P90 + SHAP 解释 + 3 模型对比 | scikit-learn + LightGBM |
| 简历匹配 | 技能提取 + 语义匹配 + 缺失分析 | Sentence-Transformers |
| RAG 问答 | 岗位智能问答 (1,324 条成都岗位向量化) | ChromaDB + Ollama + LangChain |
| Agent 模块 | 7 工具 + Ollama tool calling + 多轮对话 | Ollama qwen2.5:7b |
| 岗位推送 | 订阅管理 + 去重 + 每日 22:00 自动推送 | Cron + SQLite |
| JD 分析 | 隐藏技能提取 + 软技能 + 工作内容 + 职业路径 | NLP + 技能共现矩阵 |
| 公司画像 | 排行榜 / 画像 / 对比 / 行业洞察 | SQL 聚合 + 质量标记 |
| 智能报告 | 一键周报/月报 Markdown + HTML | CLI + Streamlit UI |
| REST API | 19 端点 · 请求日志 · 限流 | FastAPI + Uvicorn |
| 定时采集 | 每日 09:00 自动采集 + 告警 | Cron + 51job mobile |
| 数据健康 | 每周一 10:00 自动检查 | Cron + JSON 报告 |
| 模型重训练 | 每周一 04:00 自动重训练 | Cron + weekly_retrain.py |

## 数据规模

- **总岗位**: 11,476 条 (活跃) · **成都**: 1,307 条
- **薪资覆盖**: 100% (含 5,776 条大厂预测补全)
- **JD 描述覆盖**: 74.5%
- **技能覆盖**: 90.4%
- **字段覆盖**: company_size 100% · education 100% · industry 100% · financing_stage 100%
- **来源**: 51job(2,839) > 网易(2,284) > 小米(2,000) > job51(1,510) > job51_mobile(1,328) > 美团(593) > 阿里(517) > 字节(253) > 百度(213) > 腾讯(77)
- **城市**: 279 城市
- **全国均薪**: ¥17,746/月 · **成都均薪**: ¥15,015/月
- **薪资模型**: R²=0.35 (RandomForest, MAE ¥3,973, 纯真实薪资训练)

## 19 个 Tab 标签页

```
📈 概览 │ 🧠 观点 │ 📊 趋势 │ 💰 薪资分析 │ 🌍 城市对比
📋 明细 │ 🐼 成都深度 │ 📚 学习路线 │ 🔗 技能网络 │ 📈 薪资追踪
🏢 雇主画像 │ 🎯 智能推荐 │ 🏅 竞争力 │ 🤖 LLM 增强 │ 🧠 LLM 分析
🔮 薪资预测 │ 🏙 成都vs全国 │ 🎯 岗位推荐 │ 💬 RAG问答 │ 📡 采集监控
📄 简历匹配 │ 📰 岗位推送 │ 🔍 JD分析 │ 🏢 公司画像 │ 📄 报告生成
💼 谈薪助手 │ 🎯 求职助手 │ 📸 时序快照 │ 📰 智能周报
```

## 快速启动

```bash
# 1. 安装依赖
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. 启动仪表盘
streamlit run app.py

# 3. 启动 API（带 Swagger 文档）
uvicorn src.api.main:app --reload --port 8502
# Swagger UI: http://localhost:8502/docs

# 4. RAG 问答（需 Ollama）
ollama pull qwen2.5:7b && ollama pull nomic-embed-text
python -m src.rag.build_index  # 构建向量索引

# 5. 每日采集
python scripts/daily_crawl.py

# 6. 生成周报
python scripts/generate_report.py --city 成都 --days 7
```

## Docker 部署

```bash
docker compose up -d
# 初始化 Ollama 模型
docker compose exec ollama bash /docker-init.sh
```

服务端口：
- Streamlit: http://localhost:8501
- FastAPI (Swagger): http://localhost:8502/docs
- Ollama: http://localhost:11434
- Nginx: http://localhost:80

## 项目结构

```
job-market-analytics/
├── app.py                        # Streamlit 入口 (19 Tab)
├── pages/                        # 多页应用 (7 页面)
├── src/
│   ├── api/                      # FastAPI REST API (19 端点)
│   ├── analytics/                # 分析模块
│   │   ├── salary_predictor.py   # 薪资预测 v2 (分位数回归 + 3 模型)
│   │   ├── salary_advisor.py     # 薪资谈判助手
│   │   ├── career_copilot.py     # 求职助手 (JD解读/简历定制/面试题/技能差距)
│   │   ├── resume_matcher.py     # 简历匹配 (S-BERT 语义)
│   │   ├── job_pusher.py         # 岗位推送引擎 (订阅 + 去重)
│   │   ├── jd_analyzer.py        # JD 深度分析 (隐藏技能 + 职业路径)
│   │   ├── company_profiler.py   # 公司画像引擎
│   │   ├── snapshot_engine.py    # 时序快照引擎
│   │   ├── weekly_report.py      # 智能周报引擎
│   │   ├── report_generator.py   # 智能报告生成器
│   │   └── position_benchmark.py # 岗位对标
│   ├── agent/                    # Agent 模块 (7 工具 + tool calling)
│   ├── ui/                       # 29 个 UI 模块
│   ├── scraping/                  # 采集器
│   ├── rag/                       # RAG 问答系统
│   └── database.py
├── scripts/                      # 脚本
│   ├── daily_crawl.py            # 每日采集 + 告警
│   ├── collect_baidu.py          # 百度招聘采集器
│   ├── generate_report.py        # 报告生成 CLI
│   ├── weekly_retrain.py         # 模型自动重训练
│   └── daily_push.py             # 岗位推送 CLI
├── tests/                        # 181 个测试
├── data/                         # SQLite + 原始数据 + 报告
├── docker-compose.yml            # 容器编排
├── Dockerfile
└── .github/workflows/ci.yml      # GitHub Actions CI
```

## API 端点 (19)

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/health` | 健康检查 |
| GET | `/api/overview` | 市场总览 KPI |
| GET | `/api/search` | 岗位搜索 |
| GET | `/api/skills` | 技能排行 |
| GET | `/api/jobs` | 岗位列表 (多维度筛选+分页) |
| GET | `/api/cities` | 城市统计排行 |
| GET | `/api/sources` | 来源分布 |
| GET | `/api/trends` | 趋势查询 (时序快照) |
| GET | `/api/weekly` | 周报摘要 |
| POST | `/api/predict` | 薪资预测 (P10~P90) |
| POST | `/api/benchmark` | 岗位对标 |
| POST | `/api/resume-match` | 简历匹配 |
| POST | `/api/skill-gap` | 技能差距分析 |
| POST | `/api/negotiate` | 薪资谈判建议 |
| POST | `/api/career/jd-analysis` | JD 智能解读 |
| POST | `/api/career/resume-optimize` | 简历定制建议 |
| POST | `/api/career/interview` | 面试题生成 |
| GET | `/api/heatmap` | 薪资热力图 |
| GET | `/api/stats/chengdu` | 成都市场统计 |

> Swagger UI: `http://localhost:8502/docs` · ReDoc: `http://localhost:8502/redoc`

## 测试

```bash
python -m pytest tests/ -q
# 181 passed
```

## 技术栈

- **后端**: Python 3.9+ · FastAPI · SQLite
- **前端**: Streamlit · Plotly
- **ML**: scikit-learn · LightGBM · Sentence-Transformers
- **RAG**: ChromaDB · Ollama · LangChain
- **Agent**: Ollama tool calling · qwen2.5:7b
- **采集**: xbrowser + CDP · websockets · HTML 解析
- **部署**: Docker · Nginx · GitHub Actions

## 项目统计

- **代码量**: ~37,000 行 / 169 个 Python 文件
- **测试覆盖**: 102 个测试用例
- **Tab 数**: 26
- **数据量**: 11,614 条岗位 · 279 城市 · 3,553 家公司 · 10 来源
