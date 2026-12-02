# 模块索引

## `src/agent`

- `src/agent/agent.py` — agent.py — Ollama 驱动的招聘数据 Agent
- `src/agent/tools.py` — tools.py — Agent 可调用的工具集

## `src/analytics`

- `src/analytics/companies.py` — 公司画像分析 — 雇主维度：规模分布、融资阶段、热门雇主排名。
- `src/analytics/company_profiler.py` — 公司画像引擎 — 内部数据聚合 + 招聘行为分析。
- `src/analytics/competitiveness.py` — 求职竞争力指数 — 多维评分模型（纯计算，无需 LLM）。
- `src/analytics/jd_analyzer.py` — JD 深度分析引擎 — 从岗位描述中提取隐藏技能、软技能、工作内容。
- `src/analytics/job_pusher.py` — 岗位订阅推送引擎 — 定时扫描新岗位，匹配用户订阅条件，生成推送内容。
- `src/analytics/job_recommender.py` — 成都+远程 智能岗位推荐引擎。
- `src/analytics/llm_analyzer.py` — LLM 增强分析引擎 — 编码 AI 专家判断规则，批量结构化评估岗位。
- `src/analytics/llm_prompts.py` — LLM 增强 — 生成高质量 Prompt，零 API Key 消耗。
- `src/analytics/position_benchmark.py` — 岗位对标分析器 — 跨城市/公司/技能维度的市场定位分析。
- `src/analytics/purchasing_power.py` — 购买力薪资调整 — 生活成本归一化。
- `src/analytics/recommender.py` — 岗位推荐引擎 — 基于技能匹配 + 薪资拟合 + 多维度加权的智能推荐。
- `src/analytics/report_generator.py` — 智能报告生成器 — 整合全部分析模块，一键生成周报/月报。
- `src/analytics/resume_matcher.py` — 简历匹配器 — 解析简历/岗位，计算技能匹配度和综合推荐分。
- `src/analytics/resume_parser.py` — 简历文件解析器 — 支持 .docx / .pdf / .txt 简历上传解析。
- `src/analytics/salary_parser.py` — 薪资文本增强解析器 — 补全中文格式解析 + 年薪换算。
- `src/analytics/salary_predictor.py` — 薪资预测模型 v2 — 多特征工程 + 集成模型 + SHAP 解释。
- `src/analytics/salary_tracker.py` — 薪资历史追踪器 — 记录并查询技能薪资随时间的变化。
- `src/analytics/semantic_search.py` — 语义搜索 - 基于 sentence-transformers 的岗位技能语义搜索。
- `src/analytics/skill_network.py` — 技能共现网络分析 — 基于岗位技能组合构建共现图，做社区发现与可视化。
- `src/analytics/skill_trend.py` — 技能需求趋势分析 — 按月追踪技能需求变化，区分上升期/稳定期/衰退期。
- `src/analytics/tfidf_search.py` — TF-IDF 岗位搜索 — sentence-transformers 不可用时的备选方案。

## `src/api`

- `src/api/main.py` — FastAPI 服务 — 岗位市场分析 REST API 入口。
- `src/api/models.py` — FastAPI Pydantic 请求/响应模型定义。

## `src`

- `src/cleaning.py` — 数据清洗工具：薪资解析、技能抽取、去重键生成、文本归一化。

## `src`

- `src/database.py` — SQLite 数据库层：建表、CSV 增量 upsert 导入、采集运行记录。

## `src`

- `src/insights.py` — 行动级观点引擎 - 不仅描述现象，更给出可执行的行动建议。

## `src/nlp`

- `src/nlp/job_classifier.py` — 岗位自动分类器。
- `src/nlp/skill_extractor.py` — NLP 增强技能提取器。

## `src/rag`

- `src/rag/config.py` — core/config.py — 配置管理
- `src/rag/data_loader.py` — core/data_loader.py — 岗位数据加载与格式化
- `src/rag/embeddings.py` — core/embeddings.py — 向量编码（sentence-transformers 优先 / Ollama fallback）
- `src/rag/llm_client.py` — core/llm_client.py — Ollama LLM 客户端
- `src/rag/rag_chain.py` — core/rag_chain.py — RAG 主链：检索 → 增强 → 生成
- `src/rag/retriever.py` — core/retriever.py — 检索策略
- `src/rag/vectorstore.py` — core/vectorstore.py — ChromaDB 向量数据库管理

## `src`

- `src/sample_data.py` — 

## `src`

- `src/schema.py` — DataFrame Schema 定义 — 使用 Pandera 声明式验证。

## `src/scraping`

- `src/scraping/anti_crawl.py` — 反爬工具：随机等待、UA 轮换、行为模拟、重试装饰器。
- `src/scraping/base.py` — 采集器基类：限速、重试、日志、进度追踪、断点续跑。
- `src/scraping/models.py` — 采集框架数据结构定义。
- `src/scraping/pipeline.py` — 数据管道：raw JSONL → 归一化 → 兼容 CSV。
- `src/scraping/quality.py` — 质量报告：统计字段缺失率、解析成功率、重复率。
- `src/scraping/sources/company_site.py` — 企业官网招聘页采集器。
- `src/scraping/sources/job51.py` — 前程无忧（51job）采集器。
- `src/scraping/sources/job51_xbrowser.py` — 前程无忧（51job）xbrowser 采集器。
- `src/scraping/sources/mobile_51job.py` — 51job 移动站采集器 v3 — xbrowser 页面管理 + CDP 交互

## `src`

- `src/skill_dict.py` — 技能关键词字典 — 子串匹配用。

## `src`

- `src/skill_guide.py` — 技能深度学习路线指南。

## `src`

- `src/trends.py` — 趋势分析引擎 - 从时间维度挖掘市场变化方向。

## `src/ui`

- `src/ui/agent_chat.py` — src/ui/agent_chat.py — Agent 对话 Tab 页（流式显示推理过程）
- `src/ui/chengdu_special.py` — 成都岗位市场深度专题分析 — 独立标签页。
- `src/ui/chengdu_vs_national.py` — 成都 vs 全国深度对比分析 — Streamlit 仪表盘标签页。
- `src/ui/cities.py` — 城市比较标签页 — 多城市薪资对比、岗位分布、购买力分析。
- `src/ui/collection_monitor.py` — 采集监控标签页 — 数据源健康度、采集历史、数据增量趋势。
- `src/ui/company_profiler.py` — 公司画像标签页 — 公司排行榜 / 画像 / 对比 / 行业洞察。
- `src/ui/competitiveness.py` — 竞争力指数标签页 — 输入画像 → 多维评分 → 城市排名。
- `src/ui/employers.py` — 雇主画像标签页 — 扎根城市：公司生态图谱、薪酬梯队、技术栈聚类、增长信号。
- `src/ui/insights.py` — 观点/洞察标签页 — 基于数据自动生成分析文本。
- `src/ui/jd_analyzer.py` — JD 深度分析 + 职业路径规划标签页。
- `src/ui/job_pusher.py` — 岗位推送标签页 — 订阅管理 + 新岗位推送预览。
- `src/ui/job_recommender.py` — 🎯 岗位推荐 标签页 — 成都+远程 智能推荐引擎。
- `src/ui/llm_analysis.py` — LLM 增强分析标签页 — 展示 AI 视角的岗位评估结果。
- `src/ui/llm_prompts.py` — LLM 增强标签页 — 生成 Prompt → 复制到免费 LLM → 贴回结果。
- `src/ui/overview.py` — 概览标签页 — KPI 卡片、类别分布、薪资分布、热门技能。
- `src/ui/pdf_report.py` — PDF 报告导出 — 一键生成当前筛选条件下的分析报告。
- `src/ui/rag_chat.py` — src/ui/rag_chat.py — RAG 问答 Tab 页
- `src/ui/recommender.py` — 岗位智能推荐标签页 — 技能匹配 + 薪资拟合 + 多维度加权。
- `src/ui/report_generator.py` — 报告生成器 UI — 一键生成周报/月报，支持预览和下载。
- `src/ui/resume_matcher.py` — 简历匹配标签页 — 上传简历文件/粘贴文本，获取岗位推荐与技能分析。
- `src/ui/salary.py` — 薪资分析标签页 — 经验/学历/规模 薪资分布 + 年薪换算。
- `src/ui/salary_matrix.py` — 薪资区间矩阵 — 城市×经验的 P25/P50/P75 热力图。
- `src/ui/salary_predictor.py` — 薪资预测仪表盘标签页 v2 — 交互式预测 + 模型对比 + SHAP 解释 + 批量矩阵
- `src/ui/salary_trend.py` — 薪资趋势标签页 — 技能薪资历史走势追踪。
- `src/ui/skill_guide.py` — 学习路线标签页 — 技能学习路径、市场数据、ROI 分析。
- `src/ui/skill_network.py` — 技能共现网络标签页 — 交互式技能关系图、社区检测、路径发现。
- `src/ui/table.py` — 岗位明细表格标签页 — 可排序、可过滤的完整数据列表 + 详情展开。
- `src/ui/trends.py` — 趋势分析标签页 — 岗位发布趋势、技能 ROI 模型、类别薪资对比。
